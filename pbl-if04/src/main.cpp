#include <Arduino.h>
#include "HX711.h"

// ==========================================
// 1. KONFIGURASI PIN ESP32
// ==========================================
// Sensor Ultrasonik 1 & 2 (Level Kompartemen)
const int TRIG_1 = 13; // D13
const int ECHO_1 = 14; // D14
const int TRIG_2 = 27; // D27
const int ECHO_2 = 26; // D26

// Sensor Ultrasonik 3 (Pemicu Kamera AI / US_TRIGGER)
// Catatan: GPIO 25 & 26 sudah dipakai Servo 2 & ECHO_2, sehingga US_TRIGGER memakai GPIO 23 & 34
const int TRIG_3 = 23; // D23 (Langsung ke TRIG HC-SR04)
const int ECHO_3 = 34; // D34 (Input-only, WAJIB lewat pembagi tegangan resistor agar 5V -> ~3.3V)

// Load Cell 1 & 2 (Modul HX711)
const int LC1_DT  = 32; // D32
const int LC1_SCK = 33; // D33
const int LC2_DT  = 19; // D19
const int LC2_SCK = 21; // D21

// Motor Servo 1 (Pintu Buka-Tutup) & Motor Servo 2 (Penggerak Seluncuran)
const int PIN_SERVO_PINTU     = 18; // D18
const int PIN_SERVO_SELUNCUR  = 25; // D25
const int PWM_CH_PINTU        = 0;
const int PWM_CH_SELUNCUR     = 1;

// ==========================================
// 2. PENGATURAN SUDUT, BATAS PENUH & KALIBRASI
// ==========================================
const int PINTU_TUTUP = 0;
const int PINTU_BUKA  = 90;

const int SELUNCUR_KOMP_1 = 35;
const int SELUNCUR_RETURN = 90;
const int SELUNCUR_KOMP_2 = 145;

const float BATAS_PENUH_CM = 5.0; // Kotak 25 cm: jarak <= 5 cm berarti terisi >= 80% (PENUH)
const float BATAS_DETEKSI_MIN_CM = 3.0;          // Batas minimal jarak deteksi ideal (cm)
const float BATAS_DETEKSI_MAX_CM = 15.0;         // Batas maksimal jarak deteksi ideal (cm)
const unsigned long TELEMETRY_INTERVAL_MS = 60000UL;  // 1 menit (60 detik)
const unsigned long TRIGGER_POLL_MS = 200UL;          // Baca US_TRIGGER setiap 200 ms
const int TRIGGER_STABLE_COUNT = 5;                   // 5 x 200 ms = ~1 detik stabil sebelum DETECT
const unsigned long DETECT_COOLDOWN_MS = 5000UL;      // Jeda 5 detik setelah selesai memilah
const unsigned long DETECT_TIMEOUT_MS = 15000UL;      // Reset otomatis jika RPi tidak merespons 15 detik

float KALIBRASI_LC1 = 420.0;
float KALIBRASI_LC2 = 420.0;

HX711 scale1;
HX711 scale2;

unsigned long lastTelemetryMs = 0;
unsigned long lastTriggerPollMs = 0;
unsigned long lastProcessFinishMs = 0;
unsigned long lastDetectSentMs = 0;
int triggerStableCount = 0;
bool menungguHasilAI = false;

// ==========================================
// 3. FUNGSI PEMBACAAN SENSOR & PENGGERAK SERVO
// ==========================================
float bacaJarakCM(int pinTrig, int pinEcho) {
  digitalWrite(pinTrig, LOW);
  delayMicroseconds(2);
  digitalWrite(pinTrig, HIGH);
  delayMicroseconds(10);
  digitalWrite(pinTrig, LOW);

  long durasi = pulseIn(pinEcho, HIGH, 30000);
  if (durasi == 0) return -1.0;
  return (durasi * 0.0343f) / 2.0f;
}

void gerakkanServoTunggal(int pinServo, int pwmChannel, int sudutTujuan) {
  int pulseUs = map(sudutTujuan, 0, 180, 500, 2400);
  uint32_t duty = (uint32_t)(((float)pulseUs / 20000.0f) * 65535.0f);

#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(pinServo, 50, 16);
  ledcWrite(pinServo, duty);
  delay(650);
  ledcDetach(pinServo);
#else
  ledcSetup(pwmChannel, 50, 16);
  ledcAttachPin(pinServo, pwmChannel);
  ledcWrite(pwmChannel, duty);
  delay(650);
  ledcDetachPin(pinServo);
#endif
}

void bersihkanBufferSerial() {
  while (Serial.available() > 0) {
    Serial.read();
  }
}

void prosesPilah(int tujuan) {
  bersihkanBufferSerial();

  float jarak1 = bacaJarakCM(TRIG_1, ECHO_1);
  delay(40);
  float jarak2 = bacaJarakCM(TRIG_2, ECHO_2);

  int targetTujuan = tujuan;

  if (tujuan == 1 && jarak1 > 0 && jarak1 <= BATAS_PENUH_CM) {
    Serial.println("[DITOLAK] Kompartemen 1 (Baterai) PENUH! Dialihkan ke Return Tray.");
    targetTujuan = 0;
  } else if (tujuan == 2 && jarak2 > 0 && jarak2 <= BATAS_PENUH_CM) {
    Serial.println("[DITOLAK] Kompartemen 2 (PCB) PENUH! Dialihkan ke Return Tray.");
    targetTujuan = 0;
  }

  // LANGKAH 1: Arahkan Servo 2 (Seluncuran) terlebih dahulu
  if (targetTujuan == 1) {
    Serial.println("[MULAI] Memilah ke Kompartemen 1 (Baterai)...");
    gerakkanServoTunggal(PIN_SERVO_SELUNCUR, PWM_CH_SELUNCUR, SELUNCUR_KOMP_1);
  } else if (targetTujuan == 2) {
    Serial.println("[MULAI] Memilah ke Kompartemen 2 (PCB)...");
    gerakkanServoTunggal(PIN_SERVO_SELUNCUR, PWM_CH_SELUNCUR, SELUNCUR_KOMP_2);
  } else {
    Serial.println("[MULAI] Mengarahkan ke Return Tray...");
    gerakkanServoTunggal(PIN_SERVO_SELUNCUR, PWM_CH_SELUNCUR, SELUNCUR_RETURN);
  }

  // LANGKAH 2: Buka Servo 1 (Pintu Penahan)
  Serial.println("[2/4] Membuka pintu penahan sampah...");
  gerakkanServoTunggal(PIN_SERVO_PINTU, PWM_CH_PINTU, PINTU_BUKA);
  delay(1200);

  // LANGKAH 3: Tutup kembali Servo 1
  Serial.println("[3/4] Menutup pintu penahan...");
  gerakkanServoTunggal(PIN_SERVO_PINTU, PWM_CH_PINTU, PINTU_TUTUP);

  // LANGKAH 4: Kembalikan Servo 2 ke posisi siaga
  Serial.println("[4/4] Mengembalikan seluncuran ke posisi siaga...");
  gerakkanServoTunggal(PIN_SERVO_SELUNCUR, PWM_CH_SELUNCUR, SELUNCUR_RETURN);

  bersihkanBufferSerial();
  menungguHasilAI = false;
  triggerStableCount = 0;
  lastProcessFinishMs = millis();
  Serial.println("[SELESAI] Siklus pemilahan selesai.");
}

void kirimTelemetriSensor();

void cekTriggerSampah() {
  unsigned long now = millis();

  // Timeout pengaman jika Raspberry Pi tidak membalas setelah DETECT dikirim
  if (menungguHasilAI) {
    if (now - lastDetectSentMs >= DETECT_TIMEOUT_MS) {
      Serial.println("[WARN] Timeout menunggu hasil AI. Kembali ke mode standby.");
      menungguHasilAI = false;
      triggerStableCount = 0;
      lastProcessFinishMs = now;
    }
    return;
  }

  // Jangan memicu ulang selama masa cooldown
  if (now - lastProcessFinishMs < DETECT_COOLDOWN_MS) {
    triggerStableCount = 0;
    return;
  }

  // Baca US_TRIGGER secara non-blocking setiap 200 ms
  if (now - lastTriggerPollMs < TRIGGER_POLL_MS) {
    return;
  }
  lastTriggerPollMs = now;

  float j3 = bacaJarakCM(TRIG_3, ECHO_3);
  if (j3 >= BATAS_DETEKSI_MIN_CM && j3 <= BATAS_DETEKSI_MAX_CM) {
    triggerStableCount++;
    if (triggerStableCount >= TRIGGER_STABLE_COUNT) {
      Serial.println("DETECT"); // Sinyal pemicu untuk Raspberry Pi (~1 detik stabil)
      menungguHasilAI = true;
      triggerStableCount = 0;
      lastDetectSentMs = now;
    }
  } else {
    triggerStableCount = 0;
  }
}

// ==========================================
// 4. SETUP & LOOP UTAMA
// ==========================================
void setup() {
  Serial.begin(115200);
  delay(1000);

  pinMode(TRIG_1, OUTPUT);
  pinMode(ECHO_1, INPUT);
  pinMode(TRIG_2, OUTPUT);
  pinMode(ECHO_2, INPUT);

  pinMode(TRIG_3, OUTPUT);
  pinMode(ECHO_3, INPUT);

  gerakkanServoTunggal(PIN_SERVO_PINTU, PWM_CH_PINTU, PINTU_TUTUP);
  gerakkanServoTunggal(PIN_SERVO_SELUNCUR, PWM_CH_SELUNCUR, SELUNCUR_RETURN);

  Serial.println("Menginisialisasi Load Cell 1 & 2 (pastikan wadah kosong)...");
  scale1.begin(LC1_DT, LC1_SCK);
  scale2.begin(LC2_DT, LC2_SCK);
  scale1.set_scale(KALIBRASI_LC1);
  scale2.set_scale(KALIBRASI_LC2);
  if (scale1.wait_ready_timeout(1000)) scale1.tare();
  if (scale2.wait_ready_timeout(1000)) scale2.tare();

  Serial.println("====================================================");
  Serial.println("  SELURUH SISTEM SIAP (3 ULTRASONIK + 2 LOAD CELL + 2 SERVO)");
  Serial.println("  Perintah: '1' = Baterai | '2' = PCB | '0' = Return | 't' = Tare | 's' = Cek Sensor");
  Serial.println("====================================================");

  kirimTelemetriSensor();
  lastTelemetryMs = millis();
}

void kirimTelemetriSensor() {
  float j1 = bacaJarakCM(TRIG_1, ECHO_1);
  delay(40);
  float j2 = bacaJarakCM(TRIG_2, ECHO_2);
  delay(40);
  float j3 = bacaJarakCM(TRIG_3, ECHO_3);

  float berat1 = 0.0, berat2 = 0.0;
  if (scale1.is_ready()) {
    berat1 = scale1.get_units(2);
    if (berat1 < 0) berat1 = 0.0;
  }
  if (scale2.is_ready()) {
    berat2 = scale2.get_units(2);
    if (berat2 < 0) berat2 = 0.0;
  }

  Serial.print("DATA | K1: ");
  if (j1 < 0) Serial.print("ERR, ");
  else { Serial.print(j1, 1); Serial.print("cm, "); }
  Serial.print(berat1, 1); Serial.print("g");
  if (j1 > 0 && j1 <= BATAS_PENUH_CM) Serial.print(" [PENUH]");

  Serial.print("  ||  K2: ");
  if (j2 < 0) Serial.print("ERR, ");
  else { Serial.print(j2, 1); Serial.print("cm, "); }
  Serial.print(berat2, 1); Serial.print("g");
  if (j2 > 0 && j2 <= BATAS_PENUH_CM) Serial.print(" [PENUH]");

  Serial.print("  ||  DETEKSI: ");
  if (j3 < 0) Serial.print("ERR");
  else { Serial.print(j3, 1); Serial.print("cm"); }
  Serial.println();
}

void loop() {
  // 1. Terima perintah dari Serial Monitor / Raspberry Pi
  while (Serial.available() > 0) {
    char cmd = (char)Serial.read();
    if (cmd == '\n' || cmd == '\r' || cmd == ' ') continue;

    if (cmd == '1') {
      prosesPilah(1);
    } else if (cmd == '2') {
      prosesPilah(2);
    } else if (cmd == '0') {
      prosesPilah(0);
    } else if (cmd == 't' || cmd == 'T') {
      Serial.println("[INFO] Melakukan Tare (nol-kan timbangan)...");
      if (scale1.is_ready()) scale1.tare();
      if (scale2.is_ready()) scale2.tare();
      Serial.println("[INFO] Tare selesai.");
    } else if (cmd == 's' || cmd == 'S') {
      kirimTelemetriSensor();
      lastTelemetryMs = millis();
    }
  }

  // 2. Cek benda lewat sensor ultrasonik ke-3 (US_DETECT)
  cekTriggerSampah();

  // 3. Kirim telemetri sensor tiap 1 menit
  unsigned long now = millis();
  if (now - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = now;
    kirimTelemetriSensor();
  }
}