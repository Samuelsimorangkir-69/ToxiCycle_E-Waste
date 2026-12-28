# ============================================================
# ToxiCycle-IoT: Inference Raspberry Pi <-> ESP32 (2 Kompartemen)
# Kompartemen 1: Baterai ('1') | Kompartemen 2: PCB ('2')
# Rejection Threshold AI Baku = 0.50 (50%) -> Return Tray ('0')
# Sinkron dengan firmware pbl-if04/src/main.cpp (Serial 115200 baud)
# ============================================================

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import cv2
from ultralytics import YOLO

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    serial = None
    list_ports = None


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_ONNX_MODEL = BASE_DIR / "models" / "best.onnx"
DEFAULT_PT_MODEL = BASE_DIR / "models" / "best.pt"

# Sesuai dokumen penyelarasan perangkat: ambang penolakan baku 0.50 (50%)
DEFAULT_CONF_THRESHOLD = 0.50
DEFAULT_BAUDRATE = 115200

COMPARTMENT_ROUTING = {
    "Baterai": {
        "kompartemen": 1,
        "kode": "KOMP_1",
        "serial_cmd": "1",
        "label": "Kompartemen 1 (Baterai)",
    },
    "PCB": {
        "kompartemen": 2,
        "kode": "KOMP_2",
        "serial_cmd": "2",
        "label": "Kompartemen 2 (PCB)",
    },
}


def resolve_model_path(explicit_path):
    """Pick explicit model path, or auto-select best.onnx / best.pt in ai/models/."""
    if explicit_path:
        path = Path(explicit_path)
        if not path.exists():
            raise FileNotFoundError(f"File model tidak ditemukan: {path}")
        return path

    if DEFAULT_ONNX_MODEL.exists():
        return DEFAULT_ONNX_MODEL
    if DEFAULT_PT_MODEL.exists():
        return DEFAULT_PT_MODEL

    raise FileNotFoundError(
        "Model belum tersedia di ai/models/. "
        "Pastikan file best.onnx atau best.pt ada di folder ai/models/."
    )


def decide_routing(result, conf_threshold=DEFAULT_CONF_THRESHOLD):
    """Return sorting decision for the highest-confidence detection in a frame."""
    boxes = result.boxes
    if boxes is None or len(boxes) == 0:
        return {
            "status": "REJECT",
            "kode_aktuator": "RETURN_TRAY",
            "serial_cmd": "0",
            "label": "UNKNOWN / BUKAN E-WASTE",
            "kelas": None,
            "confidence": 0.0,
        }

    best_idx = int(boxes.conf.argmax().item())
    best_conf = float(boxes.conf[best_idx].item())
    cls_id = int(boxes.cls[best_idx].item())
    cls_name = result.names.get(cls_id, str(cls_id))

    if best_conf < conf_threshold or cls_name not in COMPARTMENT_ROUTING:
        return {
            "status": "REJECT",
            "kode_aktuator": "RETURN_TRAY",
            "serial_cmd": "0",
            "label": "UNKNOWN / BUKAN E-WASTE",
            "kelas": cls_name,
            "confidence": round(best_conf, 4),
        }

    target = COMPARTMENT_ROUTING[cls_name]
    return {
        "status": "VALID",
        "kode_aktuator": target["kode"],
        "serial_cmd": target["serial_cmd"],
        "kompartemen": target["kompartemen"],
        "label": target["label"],
        "kelas": cls_name,
        "confidence": round(best_conf, 4),
    }


def detect_esp32_port():
    """Auto-detect USB serial port connected to ESP32."""
    if list_ports is None:
        return None

    ports = list(list_ports.comports())
    priority_keywords = ("ttyusb", "ttyacm", "usbserial", "slab_usbtouart", "wchusbserial", "cp210", "ch340", "esp32")

    for port in ports:
        combined = f"{port.device} {port.description} {port.hwid}".lower()
        if any(k in combined for k in priority_keywords):
            return port.device
    return None


class Esp32SerialBridge:
    """Manage synchronous USB Serial communication with pbl-if04 ESP32 firmware."""

    def __init__(self, port="auto", baudrate=DEFAULT_BAUDRATE):
        if serial is None:
            raise RuntimeError(
                "Library pyserial belum terpasang. Jalankan 'bash ai/install_pi.sh' "
                "atau pakai '--no-serial' untuk mode kamera tanpa ESP32."
            )

        resolved_port = detect_esp32_port() if port == "auto" else port
        if not resolved_port:
            raise RuntimeError(
                "Port USB ESP32 tidak ditemukan otomatis. Hubungkan kabel USB ESP32 ke Raspberry Pi "
                "atau tentukan manual dengan '--serial-port /dev/ttyUSB0' (atau pakai '--no-serial')."
            )

        self.port = resolved_port
        self.baudrate = baudrate
        self.conn = serial.Serial(self.port, self.baudrate, timeout=0.1)
        self.last_telemetry = None

        # Beri jeda saat port terbuka karena ESP32 sering reset otomatis via DTR/RTS
        print(f"Menghubungkan ke ESP32 di {self.port} ({self.baudrate} baud)...")
        deadline = time.time() + 2.5
        while time.time() < deadline:
            line = self._readline_nonempty()
            if line and "SELURUH SISTEM SIAP" in line:
                break
        self.conn.reset_input_buffer()
        print("ESP32 siap menerima perintah pemilahan ('1'=Baterai, '2'=PCB, '0'=Return Tray).")

    def _readline_nonempty(self):
        if not self.conn.is_open:
            return None
        raw = self.conn.readline()
        if not raw:
            return None
        text = raw.decode("utf-8", errors="ignore").strip()
        return text or None

    def poll_events(self, print_log=False):
        """Drain serial lines, returning (telemetry_lines, detect_triggered)."""
        telemetry_lines = []
        detect_triggered = False
        while self.conn.in_waiting > 0:
            line = self._readline_nonempty()
            if not line:
                break
            if line == "DETECT":
                detect_triggered = True
                print("[ESP32] Trigger DETECT diterima -> membuka kamera AI...", flush=True)
            elif line.startswith("DATA |"):
                self.last_telemetry = line
                telemetry_lines.append(line)
                if print_log:
                    print(f"[ESP32] {line}", flush=True)
            elif print_log:
                print(f"[ESP32] {line}", flush=True)
        return telemetry_lines, detect_triggered

    def poll_telemetry(self, print_log=False):
        """Backward-compatible wrapper returning only DATA telemetry lines."""
        telemetry_lines, _ = self.poll_events(print_log=print_log)
        return telemetry_lines

    def send_command_and_wait(self, cmd_char, timeout_sec=8.0):
        """Send '1', '2', '0', or 't' to ESP32 and wait for '[SELESAI]' handshake."""
        self.conn.reset_input_buffer()
        self.conn.write(f"{cmd_char}\n".encode("ascii"))
        self.conn.flush()

        logs = []
        completed = False
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            line = self._readline_nonempty()
            if not line:
                continue
            if line.startswith("DATA |"):
                self.last_telemetry = line
                continue
            logs.append(line)
            print(f"[ESP32] {line}", flush=True)
            if "[SELESAI]" in line or (cmd_char.lower() == "t" and "Tare selesai" in line):
                completed = True
                break

        if not completed:
            print(f"[PERINGATAN] Timeout menunggu '[SELESAI]' dari ESP32 untuk perintah '{cmd_char}'.", flush=True)
        return completed, logs

    def close(self):
        if self.conn and self.conn.is_open:
            self.conn.close()


class TrayOccupancyDetector:
    """Detect whether the drop-box input tray is empty (IDLE) or holds an unknown object."""

    def __init__(self, diff_ratio_threshold=0.04):
        self.diff_ratio_threshold = diff_ratio_threshold
        self.baseline = None

    @staticmethod
    def _preprocess(frame):
        small = cv2.resize(frame, (160, 120))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        return cv2.GaussianBlur(gray, (7, 7), 0)

    def reset(self):
        self.baseline = None

    def check_occupied(self, frame):
        proc = self._preprocess(frame)
        if self.baseline is None:
            self.baseline = proc.astype("float32")
            return False, 0.0

        diff = cv2.absdiff(proc, cv2.convertScaleAbs(self.baseline))
        changed_pixels = int((diff > 25).sum())
        ratio = changed_pixels / float(proc.size)
        occupied = ratio >= self.diff_ratio_threshold

        # Adaptasi lambat pada kondisi kosong agar perubahan cahaya ruangan tidak memicu Return Tray
        if not occupied:
            cv2.accumulateWeighted(proc, self.baseline, 0.02)

        return occupied, ratio


def parse_esp32_telemetry_line(line):
    """Parse 'DATA | K1: ...cm, ...g || K2: ...cm, ...g' into API compartment payloads."""
    pattern = r"K([12]):\s*(ERR(?:\s*\[[^\]]+\])?|[\d.]+cm),\s*([\d.]+)g(\s*\[PENUH\])?"
    matches = re.findall(pattern, line)
    if not matches:
        return []
    items = []
    for slot_str, dist_str, weight_str, full_flag in matches:
        is_err = dist_str.startswith("ERR")
        dist_cm = None if is_err else float(dist_str.replace("cm", "").strip())
        items.append(
            {
                "slot_number": int(slot_str),
                "ultrasonic_cm": dist_cm,
                "weight_grams": float(weight_str),
                "is_full": bool(full_flag),
            }
        )
    return items


def post_to_api(api_url, device_key, payload):
    """Send detection/telemetry JSON to Next.js /api/telemetry without blocking hardware flow."""
    if not api_url:
        return False
    req = urllib.request.Request(
        api_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-device-key": device_key or "",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        print(f"[API] Gagal kirim ke {api_url}: {err}", flush=True)
        return False


def capture_and_scan_once(model, source, conf_threshold, imgsz, num_frames=5):
    """Open camera on demand, flush buffer, pick best frame detection, then release camera."""
    cap_source = int(source) if str(source).isdigit() else source
    cap = cv2.VideoCapture(cap_source)
    if not cap.isOpened():
        raise RuntimeError(f"Gagal membuka kamera/sumber video: {source}")

    best_decision = {
        "status": "REJECT",
        "kode_aktuator": "RETURN_TRAY",
        "serial_cmd": "0",
        "label": "UNKNOWN / BUKAN E-WASTE",
        "kelas": None,
        "confidence": 0.0,
    }
    try:
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        # Buang 3 frame awal agar auto-exposure kamera stabil
        for _ in range(3):
            cap.read()
            time.sleep(0.05)

        best_valid = None
        best_reject = best_decision
        for _ in range(max(1, num_frames)):
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            results = model.predict(source=frame, imgsz=imgsz, conf=0.25, verbose=False)
            decision = decide_routing(results[0], conf_threshold=conf_threshold)
            if decision["status"] == "VALID":
                if best_valid is None or decision["confidence"] > best_valid["confidence"]:
                    best_valid = decision
            elif decision["confidence"] >= best_reject["confidence"]:
                best_reject = decision
            time.sleep(0.06)

        return best_valid if best_valid is not None else best_reject
    finally:
        cap.release()


def run_event_driven_inference(
    model,
    source,
    conf_threshold,
    imgsz,
    esp_bridge,
    show_esp_log=False,
    api_url="",
    device_key="",
    station_code="TC-PBL-01",
    scan_frames=5,
):
    """Standby mode: wait for ESP32 'DETECT' trigger, open camera, classify, reply '1'/'2'/'0'."""
    print(
        f"Mode Event-Driven aktif (Standby menunggu sinyal 'DETECT' dari ESP32 | "
        f"source={source}, conf_threshold={conf_threshold:.2f}, db_api={'AKTIF' if api_url else 'OFF'}). "
        f"Tekan Ctrl+C untuk berhenti.",
        flush=True,
    )
    try:
        while True:
            telemetry_lines, detect_triggered = esp_bridge.poll_events(print_log=show_esp_log)
            for line in telemetry_lines:
                parsed_comps = parse_esp32_telemetry_line(line)
                if parsed_comps and api_url:
                    post_to_api(
                        api_url,
                        device_key,
                        {
                            "event_type": "telemetry",
                            "station_code": station_code,
                            "compartments": parsed_comps,
                        },
                    )

            if detect_triggered:
                try:
                    decision = capture_and_scan_once(
                        model,
                        source=source,
                        conf_threshold=conf_threshold,
                        imgsz=imgsz,
                        num_frames=scan_frames,
                    )
                except Exception as err:
                    print(f"[ERROR] Gagal scan kamera saat DETECT: {err}", flush=True)
                    decision = {
                        "status": "REJECT",
                        "kode_aktuator": "RETURN_TRAY",
                        "serial_cmd": "0",
                        "label": "CAMERA_ERROR (RETURN TRAY)",
                        "kelas": None,
                        "confidence": 0.0,
                    }

                print(json.dumps(decision, ensure_ascii=False), flush=True)
                if api_url:
                    post_to_api(
                        api_url,
                        device_key,
                        {
                            "event_type": "detection",
                            "station_code": station_code,
                            **decision,
                        },
                    )
                cmd = decision["serial_cmd"]
                print(
                    f"[AKSI] Mengirim perintah '{cmd}' -> {decision['label']} "
                    f"(conf={decision.get('confidence', 0):.2f})",
                    flush=True,
                )
                esp_bridge.send_command_and_wait(cmd)
                esp_bridge.conn.reset_input_buffer()

            time.sleep(0.05)
    except KeyboardInterrupt:
        print("\nMode Event-Driven dihentikan oleh pengguna.")


def run_image_inference(model, image_path, conf_threshold, imgsz, esp_bridge=None):
    results = model.predict(source=str(image_path), imgsz=imgsz, conf=0.25, verbose=False)
    decision = decide_routing(results[0], conf_threshold=conf_threshold)
    print(json.dumps(decision, ensure_ascii=False))
    if esp_bridge is not None:
        esp_bridge.send_command_and_wait(decision["serial_cmd"])
    return decision


def run_camera_inference(
    model,
    source,
    conf_threshold,
    imgsz,
    headless,
    interval_sec,
    esp_bridge=None,
    stable_frames=3,
    cooldown_sec=1.5,
    idle_diff=0.04,
    show_esp_log=False,
):
    cap_source = int(source) if str(source).isdigit() else source
    cap = cv2.VideoCapture(cap_source)
    if not cap.isOpened():
        raise RuntimeError(f"Gagal membuka kamera/sumber video: {source}")

    print(
        f"Deteksi aktif (source={source}, conf_threshold={conf_threshold:.2f}, "
        f"esp32={'AKTIF' if esp_bridge else 'OFF'}, headless={headless}). "
        f"Tekan Ctrl+C / 'q' untuk berhenti."
    )

    tray_detector = TrayOccupancyDetector(diff_ratio_threshold=idle_diff)
    warmup_remaining = 5
    pending_cmd = None
    stable_count = 0
    last_log_time = 0.0

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            if esp_bridge is not None:
                esp_bridge.poll_telemetry(print_log=show_esp_log)

            if warmup_remaining > 0:
                tray_detector.check_occupied(frame)
                warmup_remaining -= 1
                continue

            results = model.predict(source=frame, imgsz=imgsz, conf=0.25, verbose=False)
            decision = decide_routing(results[0], conf_threshold=conf_threshold)
            occupied, diff_ratio = tray_detector.check_occupied(frame)

            # Bedakan antara tray kosong (IDLE) vs benda non-elektronik (REJECT -> Return Tray)
            if decision["status"] == "VALID":
                candidate_cmd = decision["serial_cmd"]
                state_output = decision
            elif occupied or decision["confidence"] >= 0.25:
                candidate_cmd = "0"
                state_output = decision
            else:
                candidate_cmd = None
                state_output = {
                    "status": "IDLE",
                    "kode_aktuator": "STANDBY",
                    "label": "TRAY KOSONG (MENUNGGU OBJEK)",
                    "diff_ratio": round(diff_ratio, 4),
                }

            if candidate_cmd is not None and candidate_cmd == pending_cmd:
                stable_count += 1
            elif candidate_cmd is not None:
                pending_cmd = candidate_cmd
                stable_count = 1
            else:
                pending_cmd = None
                stable_count = 0

            now = time.time()
            if now - last_log_time >= interval_sec:
                print(json.dumps(state_output, ensure_ascii=False), flush=True)
                last_log_time = now

            if esp_bridge is not None and candidate_cmd is not None and stable_count >= stable_frames:
                print(
                    f"[AKSI] Mengirim perintah '{candidate_cmd}' -> {state_output['label']} "
                    f"(conf={state_output.get('confidence', 0):.2f})",
                    flush=True,
                )
                esp_bridge.send_command_and_wait(candidate_cmd)
                time.sleep(cooldown_sec)
                tray_detector.reset()
                warmup_remaining = 3
                pending_cmd = None
                stable_count = 0

            if not headless:
                annotated = results[0].plot()
                if state_output["status"] == "VALID":
                    color = (0, 200, 83)
                    banner = f"{state_output['label']} ({state_output['confidence']*100:.1f}%)"
                elif state_output["status"] == "REJECT":
                    color = (0, 0, 255)
                    banner = f"{state_output['label']} ({state_output['confidence']*100:.1f}%)"
                else:
                    color = (180, 180, 180)
                    banner = "TRAY KOSONG (STANDBY)"

                cv2.putText(annotated, banner, (16, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.75, color, 2)
                cv2.imshow("ToxiCycle-IoT (2 Kompartemen: Baterai & PCB)", annotated)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        print("\nDeteksi dihentikan oleh pengguna.")
    finally:
        cap.release()
        if not headless:
            cv2.destroyAllWindows()


def parse_args():
    parser = argparse.ArgumentParser(
        description="ToxiCycle-IoT: Deteksi E-Waste 2 Kompartemen (Baterai & PCB) & Kontrol ESP32"
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Path model (.onnx / .pt / folder ncnn). Default: ai/models/best.onnx atau best.pt",
    )
    parser.add_argument(
        "--source",
        default="0",
        help="Kamera index (0) atau path gambar/video (default: 0)",
    )
    parser.add_argument(
        "--conf",
        type=float,
        default=DEFAULT_CONF_THRESHOLD,
        help="Ambang confidence minimum (default baku: 0.50)",
    )
    parser.add_argument("--imgsz", type=int, default=416, help="Ukuran input inferensi (default: 416)")
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Jalankan tanpa jendela GUI (cocok untuk Raspberry Pi via SSH)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=1.0,
        help="Jeda log JSON dalam detik untuk mode kamera (default: 1.0)",
    )
    parser.add_argument(
        "--serial-port",
        default="auto",
        help="Port USB Serial ESP32 (mis. /dev/ttyUSB0). Default: auto untuk kamera",
    )
    parser.add_argument(
        "--baudrate",
        type=int,
        default=DEFAULT_BAUDRATE,
        help="Baudrate Serial ESP32 (default: 115200 sesuai pbl-if04)",
    )
    parser.add_argument(
        "--no-serial",
        action="store_true",
        help="Nonaktifkan koneksi Serial ke ESP32 (hanya cetak JSON deteksi)",
    )
    parser.add_argument(
        "--stable-frames",
        type=int,
        default=3,
        help="Jumlah frame konsisten sebelum servo ESP32 dipicu (default: 3)",
    )
    parser.add_argument(
        "--cooldown",
        type=float,
        default=1.5,
        help="Jeda detik setelah siklus servo selesai sebelum deteksi ulang (default: 1.5)",
    )
    parser.add_argument(
        "--idle-diff",
        type=float,
        default=0.04,
        help="Sensitivitas perubahan piksel untuk mendeteksi benda non-elektronik di tray (default: 0.04)",
    )
    parser.add_argument(
        "--show-esp-log",
        action="store_true",
        help="Tampilkan telemetri sensor Ultrasonik & Load Cell dari ESP32 di terminal",
    )
    parser.add_argument(
        "--continuous",
        action="store_true",
        help="Paksa mode kamera terus-menerus (tanpa menunggu trigger DETECT dari ESP32)",
    )
    parser.add_argument(
        "--api-url",
        default=os.getenv("TOXICYCLE_API_URL", ""),
        help="URL endpoint Next.js Supabase ingest (mis. http://192.168.1.10:3000/api/telemetry)",
    )
    parser.add_argument(
        "--device-key",
        default=os.getenv("TOXICYCLE_DEVICE_API_KEY", ""),
        help="Kunci autentikasi perangkat (header x-device-key) sesuai .env server",
    )
    parser.add_argument(
        "--station-code",
        default=os.getenv("TOXICYCLE_STATION_CODE", "TC-PBL-01"),
        help="Kode stasiun di tabel stations Supabase (default: TC-PBL-01)",
    )
    parser.add_argument(
        "--ui-port",
        type=int,
        default=int(os.getenv("TOXICYCLE_UI_PORT", "8080")),
        help="Port web display lokal (kompatibilitas launcher run_full_pi.sh)",
    )
    parser.add_argument(
        "--no-ui",
        action="store_true",
        help="Nonaktifkan server web display lokal",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    model_path = resolve_model_path(args.model)
    print(f"Memuat model: {model_path}")
    model = YOLO(str(model_path), task="detect")

    src_path = Path(args.source)
    image_exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    is_image = src_path.exists() and src_path.suffix.lower() in image_exts

    # Pada uji 1 gambar, serial hanya aktif jika --serial-port diisi manual (menghindari gerak tidak sengaja)
    use_serial = (not args.no_serial) and (not is_image or args.serial_port != "auto")
    esp_bridge = None
    if use_serial:
        esp_bridge = Esp32SerialBridge(port=args.serial_port, baudrate=args.baudrate)

    try:
        if is_image:
            run_image_inference(
                model,
                src_path,
                conf_threshold=args.conf,
                imgsz=args.imgsz,
                esp_bridge=esp_bridge,
            )
        elif esp_bridge is not None and not args.continuous:
            run_event_driven_inference(
                model,
                source=args.source,
                conf_threshold=args.conf,
                imgsz=args.imgsz,
                esp_bridge=esp_bridge,
                show_esp_log=args.show_esp_log,
                api_url=args.api_url,
                device_key=args.device_key,
                station_code=args.station_code,
            )
        else:
            run_camera_inference(
                model,
                source=args.source,
                conf_threshold=args.conf,
                imgsz=args.imgsz,
                headless=args.headless,
                interval_sec=args.interval,
                esp_bridge=esp_bridge,
                stable_frames=args.stable_frames,
                cooldown_sec=args.cooldown,
                idle_diff=args.idle_diff,
                show_esp_log=args.show_esp_log,
            )
    finally:
        if esp_bridge is not None:
            esp_bridge.close()


if __name__ == "__main__":
    main()
