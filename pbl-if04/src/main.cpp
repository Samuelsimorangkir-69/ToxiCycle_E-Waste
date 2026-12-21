#include <Arduino.h>
#include "HX711.h"

// ==========================================
// 1. KONFIGURASI PIN ESP32
// ==========================================
// Sensor Ultrasonik 1 & 2
const int TRIG_1 = 13; // D13
const int ECHO_1 = 14; // D14
const int TRIG_2 = 27; // D27
const int ECHO_2 = 26; // D26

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
// Sudut Servo 1: Pintu Penahan Sampah
const int PINTU_TUTUP = 0;   // Menahan sampah di bawah kamera AI
const int PINTU_BUKA  = 90;  // Membuka pintu menjatuhkan sampah ke seluncuran

// Sudut Servo 2: Arah Seluncuran (Perosotan)
const int SELUNCUR_KOMP_1 = 35;  // Mengarah ke Kompartemen 1
const int SELUNCUR_RETURN = 90;  // Mengarah ke Return Tray (tengah/depan)
const int SELUNCUR_KOMP_2 = 145; // Mengarah ke Kompartemen 2

// Batas jarak ultrasonik untuk status penuh (cm)
const float BATAS_PENUH_CM = 10.0;
const unsigned long TELEMETRY_INTERVAL_MS = 180000UL; // Kirim data sensor tiap 3 menit (180 detik)

// Faktor kalibrasi Load Cell (sesuaikan setelah tes dengan beban pasti)
float KALIBRASI_LC1 = 420.0;
float KALIBRASI_LC2 = 420.0;

HX711 scale1;
HX711 scale2;
unsigned long lastTelemetryMs = 0;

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

// Menggerakkan 1 servo lalu langsung detach() agar arus tidak bertumpuk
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

  // Cek apakah kompartemen tujuan sudah penuh
  if (tujuan == 1 && jarak1 > 0 && jarak1 <= BATAS_PENUH_CM) {
    Serial.println("[DITOLAK] Kompartemen 1 (Baterai) PENUH! Dialihkan ke Return Tray.");
    targetTujuan = 0;
  } else if (tujuan == 2 && jarak2 > 0 && jarak2 <= BATAS_PENUH_CM) {
    Serial.println("[DITOLAK] Kompartemen 2 (PCB) PENUH! Dialihkan ke Return Tray.");
    targetTujuan = 0;
  }

  // LANGKAH 1: Gerakkan Servo 2 (Seluncuran) ke arah tujuan terlebih dahulu
  if (targetTujuan == 1) {
    Serial.println("[MULAI] Memilah ke Kompartemen 1 (Baterai)...");
    Serial.println("[1/4] Mengarahkan seluncuran ke Kompartemen 1...");
    gerakkanServoTunggal(PIN_SERVO_SELUNCUR, PWM_CH_SELUNCUR, SELUNCUR_KOMP_1);
  } else if (targetTujuan == 2) {
    Serial.println("[MULAI] Memilah ke Kompartemen 2 (PCB)...");
    Serial.println("[1/4] Mengarahkan seluncuran ke Kompartemen 2...");
    gerakkanServoTunggal(PIN_SERVO_SELUNCUR, PWM_CH_SELUNCUR, SELUNCUR_KOMP_2);
  } else {
    Serial.println("[MULAI] Mengarahkan ke Return Tray...");
    Serial.println("[1/4] Mengarahkan seluncuran ke Return Tray...");
    gerakkanServoTunggal(PIN_SERVO_SELUNCUR, PWM_CH_SELUNCUR, SELUNCUR_RETURN);
  }

  // LANGKAH 2: Buka Servo 1 (Pintu Penahan) agar sampah jatuh ke seluncuran
  Serial.println("[2/4] Membuka pintu penahan sampah...");
  gerakkanServoTunggal(PIN_SERVO_PINTU, PWM_CH_PINTU, PINTU_BUKA);
  delay(1200); // Tunggu sampah meluncur masuk ke kompartemen

  // LANGKAH 3: Tutup kembali Servo 1 (Pintu Penahan)
  Serial.println("[3/4] Menutup pintu penahan...");
  gerakkanServoTunggal(PIN_SERVO_PINTU, PWM_CH_PINTU, PINTU_TUTUP);

  // LANGKAH 4: Kembalikan Servo 2 (Seluncuran) ke posisi siaga (Return Tray)
  Serial.println("[4/4] Mengembalikan seluncuran ke posisi siaga...");
  gerakkanServoTunggal(PIN_SERVO_SELUNCUR, PWM_CH_SELUNCUR, SELUNCUR_RETURN);

  // Kosongkan perintah duplikat yang masuk selama aktuator bergerak
  bersihkanBufferSerial();
  Serial.println("[SELESAI] Siklus pemilahan selesai.");
}

// Forward declaration agar dapat dipanggil dari setup()
void kirimTelemetriSensor();

// ==========================================
// 4. SETUP & LOOP UTAMA
// ==========================================
void setup() {
  Serial.begin(115200);
  delay(1000);

  // Setup pin Ultrasonik
  pinMode(TRIG_1, OUTPUT);
  pinMode(ECHO_1, INPUT);
  pinMode(TRIG_2, OUTPUT);
  pinMode(ECHO_2, INPUT);

  // Posisikan kedua servo secara bergantian saat start
  gerakkanServoTunggal(PIN_SERVO_PINTU, PWM_CH_PINTU, PINTU_TUTUP);
  gerakkanServoTunggal(PIN_SERVO_SELUNCUR, PWM_CH_SELUNCUR, SELUNCUR_RETURN);

  // Inisialisasi & Nol-kan (Tare) kedua Load Cell
  Serial.println("Menginisialisasi Load Cell 1 & 2 (pastikan wadah kosong)...");
  scale1.begin(LC1_DT, LC1_SCK);
  scale2.begin(LC2_DT, LC2_SCK);

  scale1.set_scale(KALIBRASI_LC1);
  scale2.set_scale(KALIBRASI_LC2);

  if (scale1.wait_ready_timeout(1000)) scale1.tare();
  if (scale2.wait_ready_timeout(1000)) scale2.tare();

  Serial.println("====================================================");
  Serial.println("  SELURUH SISTEM SIAP (ULTRASONIK + LOAD CELL + 2 SERVO)");
  Serial.println("  Perintah: '1' = Baterai | '2' = PCB | '0' = Return | 't' = Tare | 's' = Cek Sensor");
  Serial.println("====================================================");

  // Kirim 1x pembacaan awal saat boot, selanjutnya otomatis setiap 3 menit
  kirimTelemetriSensor();
  lastTelemetryMs = millis();
}

void kirimTelemetriSensor() {
  // Baca jarak kedua Ultrasonik
  float j1 = bacaJarakCM(TRIG_1, ECHO_1);
  delay(40);
  float j2 = bacaJarakCM(TRIG_2, ECHO_2);

  // Baca berat kedua Load Cell (dalam gram)
  float berat1 = 0.0;
  float berat2 = 0.0;
  if (scale1.is_ready()) {
    berat1 = scale1.get_units(2);
    if (berat1 < 0) berat1 = 0.0;
  }
  if (scale2.is_ready()) {
    berat2 = scale2.get_units(2);
    if (berat2 < 0) berat2 = 0.0;
  }

  // Kirim status lengkap ke Serial Monitor / Raspberry Pi
  Serial.print("DATA | K1: ");
  if (j1 < 0) {
    Serial.print("ERR [SENSOR_ERROR], ");
  } else {
    Serial.print(j1, 1); Serial.print("cm, ");
  }
  Serial.print(berat1, 1); Serial.print("g");
  if (j1 > 0 && j1 <= BATAS_PENUH_CM) Serial.print(" [PENUH]");

  Serial.print("  ||  K2: ");
  if (j2 < 0) {
    Serial.print("ERR [SENSOR_ERROR], ");
  } else {
    Serial.print(j2, 1); Serial.print("cm, ");
  }
  Serial.print(berat2, 1); Serial.print("g");
  if (j2 > 0 && j2 <= BATAS_PENUH_CM) Serial.print(" [PENUH]");
  Serial.println();
}

void loop() {
  // 1. Terima perintah dari Serial Monitor atau Raspberry Pi secara instan (non-blocking)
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

  // 2. Kirim telemetri sensor tiap 3 menit (180000 ms) tanpa memblokir pembacaan Serial
  unsigned long now = millis();
  if (now - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = now;
    kirimTelemetriSensor();
  }
}