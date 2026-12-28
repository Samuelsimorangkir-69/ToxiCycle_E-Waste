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
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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
# Ambang per kelas disetel agar PCB lebih responsif (0.45) & benda kotak asing tidak mudah salah jadi Baterai (0.65)
DEFAULT_CONF_THRESHOLD = 0.50
DEFAULT_CONF_BATERAI = 0.65
DEFAULT_CONF_PCB = 0.45
DEFAULT_BAUDRATE = 115200
DEFAULT_UI_PORT = 8080
DISPLAY_HTML_PATH = BASE_DIR / "display.html"

DISPLAY_MESSAGES = {
    "Baterai": (
        "Ini adalah sampah elektronik (Baterai) yang mengandung logam berat dan bahan kimia "
        "berbahaya bagi lingkungan. Sampah diterima dan diarahkan ke Kompartemen 1."
    ),
    "PCB": (
        "Ini adalah sampah elektronik (PCB) yang dapat merusak lingkungan jika dibuang sembarangan, "
        "namun bernilai tinggi untuk didaur ulang. Diarahkan ke Kompartemen 2."
    ),
    "REJECT": (
        "Objek tidak dikenali sebagai sampah elektronik (Baterai / PCB). "
        "Benda ditolak dan dikembalikan melalui Return Tray."
    ),
    "IDLE": (
        "Letakkan sampah elektronik (Baterai atau PCB) di area kamera untuk dikenali dan dipilah otomatis."
    ),
}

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


def open_hd_camera(source):
    """Open webcam at 1280x720 MJPG so PCB traces and IC details stay sharp."""
    cap_source = int(source) if str(source).isdigit() else source
    cap = cv2.VideoCapture(cap_source)
    if not cap.isOpened():
        raise RuntimeError(f"Gagal membuka kamera/sumber video: {source}")
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap


def decide_routing(result, conf_threshold=DEFAULT_CONF_THRESHOLD, class_thresholds=None):
    """Return sorting decision using per-class thresholds (prioritizing valid detections)."""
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

    thresholds = class_thresholds or {}
    best_valid = None
    best_any = None

    for idx in range(len(boxes)):
        conf = float(boxes.conf[idx].item())
        cls_id = int(boxes.cls[idx].item())
        cls_name = result.names.get(cls_id, str(cls_id))
        min_req = thresholds.get(cls_name, conf_threshold)

        if best_any is None or conf > best_any[0]:
            best_any = (conf, cls_name)

        if cls_name in COMPARTMENT_ROUTING and conf >= min_req:
            if best_valid is None or conf > best_valid[0]:
                best_valid = (conf, cls_name)

    if best_valid is not None:
        best_conf, cls_name = best_valid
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

    best_conf, cls_name = best_any
    return {
        "status": "REJECT",
        "kode_aktuator": "RETURN_TRAY",
        "serial_cmd": "0",
        "label": "UNKNOWN / BUKAN E-WASTE",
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


class LocalDisplayServer:
    """Built-in lightweight HTTP server for the Raspberry Pi 7-inch LCD Kiosk UI."""

    def __init__(self, port=DEFAULT_UI_PORT, station_code="TC-PBL-01", esp32_connected=False):
        self.port = port
        self._lock = threading.Lock()
        self._frame_cond = threading.Condition()
        self._frame_seq = 0
        self._latest_jpeg = None
        self._state = {
            "status": "IDLE",
            "classification": "Menunggu Objek",
            "waste_type": "—",
            "compartment": "—",
            "accepted_text": "Menunggu Objek",
            "confidence": 0.0,
            "station_code": station_code,
            "esp32_connected": esp32_connected,
            "message": DISPLAY_MESSAGES["IDLE"],
            "updated_at": time.time(),
        }
        self._server = None
        self._thread = None

    def update_frame(self, bgr_frame):
        ok, buf = cv2.imencode(".jpg", bgr_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if ok:
            jpg = buf.tobytes()
            with self._frame_cond:
                self._latest_jpeg = jpg
                self._frame_seq += 1
                self._frame_cond.notify_all()

    def update_state(self, state_output, station_code="TC-PBL-01", esp32_connected=False):
        status = state_output.get("status", "IDLE")
        kelas = state_output.get("kelas")
        confidence = float(state_output.get("confidence") or 0.0)

        if status == "VALID" and kelas in COMPARTMENT_ROUTING:
            target = COMPARTMENT_ROUTING[kelas]
            payload = {
                "status": "VALID",
                "classification": "Elektronik",
                "waste_type": kelas,
                "compartment": str(target["kompartemen"]),
                "accepted_text": "Diterima",
                "confidence": confidence,
                "station_code": station_code,
                "esp32_connected": esp32_connected,
                "message": DISPLAY_MESSAGES.get(kelas, DISPLAY_MESSAGES["IDLE"]),
                "updated_at": time.time(),
            }
        elif status == "REJECT":
            payload = {
                "status": "REJECT",
                "classification": "Bukan Elektronik",
                "waste_type": "Tidak Dikenali",
                "compartment": "Return Tray",
                "accepted_text": "Ditolak",
                "confidence": confidence,
                "station_code": station_code,
                "esp32_connected": esp32_connected,
                "message": DISPLAY_MESSAGES["REJECT"],
                "updated_at": time.time(),
            }
        else:
            payload = {
                "status": "IDLE",
                "classification": "Menunggu Objek",
                "waste_type": "—",
                "compartment": "—",
                "accepted_text": "Menunggu Objek",
                "confidence": 0.0,
                "station_code": station_code,
                "esp32_connected": esp32_connected,
                "message": DISPLAY_MESSAGES["IDLE"],
                "updated_at": time.time(),
            }

        with self._lock:
            self._state = payload

    def get_state_json(self):
        with self._lock:
            return json.dumps(self._state, ensure_ascii=False).encode("utf-8")

    def start(self):
        display_server = self

        class KioskHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def do_GET(self):
                path = self.path.split("?", 1)[0]
                if path in ("/", "/index.html"):
                    if not DISPLAY_HTML_PATH.exists():
                        self.send_error(404, "display.html tidak ditemukan")
                        return
                    body = DISPLAY_HTML_PATH.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif path == "/api/status":
                    body = display_server.get_state_json()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif path == "/video_feed":
                    self.send_response(200)
                    self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                    self.end_headers()
                    last_seq = -1
                    try:
                        while True:
                            with display_server._frame_cond:
                                display_server._frame_cond.wait_for(
                                    lambda: display_server._frame_seq != last_seq,
                                    timeout=1.0,
                                )
                                jpg = display_server._latest_jpeg
                                last_seq = display_server._frame_seq
                            if jpg is not None:
                                header = (
                                    b"--frame\r\n"
                                    b"Content-Type: image/jpeg\r\n"
                                    + f"Content-Length: {len(jpg)}\r\n\r\n".encode("ascii")
                                )
                                self.wfile.write(header + jpg + b"\r\n")
                                self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError, OSError):
                        return
                else:
                    self.send_error(404, "Not Found")

        ThreadingHTTPServer.allow_reuse_address = True
        self._server = ThreadingHTTPServer(("0.0.0.0", self.port), KioskHandler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        print(f"[LCD UI] Display 7-inch tersedia di http://127.0.0.1:{self.port}", flush=True)

    def stop(self):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()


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


def capture_and_scan_once(model, source, conf_threshold, imgsz, num_frames=5, display_server=None, class_thresholds=None):
    """Open HD camera on demand, flush buffer, pick best frame detection, then release camera."""
    cap = open_hd_camera(source)

    best_decision = {
        "status": "REJECT",
        "kode_aktuator": "RETURN_TRAY",
        "serial_cmd": "0",
        "label": "UNKNOWN / BUKAN E-WASTE",
        "kelas": None,
        "confidence": 0.0,
    }
    try:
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
            if display_server is not None:
                display_server.update_frame(results[0].plot())
            decision = decide_routing(
                results[0],
                conf_threshold=conf_threshold,
                class_thresholds=class_thresholds,
            )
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
    display_server=None,
    class_thresholds=None,
):
    """Standby mode: wait for ESP32 'DETECT' trigger, open camera, classify, reply '1'/'2'/'0'."""
    print(
        f"Mode Event-Driven aktif (Standby menunggu sinyal 'DETECT' dari ESP32 | "
        f"source={source}, conf_threshold={conf_threshold:.2f}, db_api={'AKTIF' if api_url else 'OFF'}, "
        f"lcd_ui={'http://127.0.0.1:' + str(display_server.port) if display_server else 'OFF'}). "
        f"Tekan Ctrl+C untuk berhenti.",
        flush=True,
    )
    hold_display_until = 0.0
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

            if display_server is not None and hold_display_until > 0 and time.time() >= hold_display_until:
                display_server.update_state({"status": "IDLE"}, station_code=station_code, esp32_connected=True)
                hold_display_until = 0.0

            if detect_triggered:
                try:
                    decision = capture_and_scan_once(
                        model,
                        source=source,
                        conf_threshold=conf_threshold,
                        imgsz=imgsz,
                        num_frames=scan_frames,
                        display_server=display_server,
                        class_thresholds=class_thresholds,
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

                if display_server is not None:
                    display_server.update_state(decision, station_code=station_code, esp32_connected=True)
                    hold_display_until = time.time() + 4.5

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


def run_image_inference(model, image_path, conf_threshold, imgsz, esp_bridge=None, class_thresholds=None):
    results = model.predict(source=str(image_path), imgsz=imgsz, conf=0.25, verbose=False)
    decision = decide_routing(results[0], conf_threshold=conf_threshold, class_thresholds=class_thresholds)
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
    idle_diff=0.08,
    show_esp_log=False,
    display_server=None,
    station_code="TC-PBL-01",
    class_thresholds=None,
):
    cap = open_hd_camera(source)

    print(
        f"Deteksi aktif (source={source}, conf_baterai={(class_thresholds or {}).get('Baterai', conf_threshold):.2f}, "
        f"conf_pcb={(class_thresholds or {}).get('PCB', conf_threshold):.2f}, "
        f"esp32={'AKTIF' if esp_bridge else 'OFF'}, "
        f"lcd_ui={'http://127.0.0.1:' + str(display_server.port) if display_server else 'OFF'}, "
        f"headless={headless}). Tekan Ctrl+C / 'q' untuk berhenti."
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
                if display_server is not None:
                    display_server.update_frame(frame)
                warmup_remaining -= 1
                continue

            results = model.predict(source=frame, imgsz=imgsz, conf=0.25, verbose=False)
            decision = decide_routing(
                results[0],
                conf_threshold=conf_threshold,
                class_thresholds=class_thresholds,
            )
            occupied, diff_ratio = tray_detector.check_occupied(frame)

            # Bedakan antara tray kosong (IDLE) vs benda non-elektronik (REJECT -> Return Tray)
            if decision["status"] == "VALID":
                candidate_cmd = decision["serial_cmd"]
                state_output = decision
            elif occupied:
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

            if display_server is not None:
                display_server.update_frame(results[0].plot())
                display_server.update_state(
                    state_output,
                    station_code=station_code,
                    esp32_connected=esp_bridge is not None,
                )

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
        help="Ambang confidence minimum umum (default: 0.50)",
    )
    parser.add_argument(
        "--conf-baterai",
        type=float,
        default=DEFAULT_CONF_BATERAI,
        help="Ambang confidence khusus kelas Baterai (default: 0.65)",
    )
    parser.add_argument(
        "--conf-pcb",
        type=float,
        default=DEFAULT_CONF_PCB,
        help="Ambang confidence khusus kelas PCB (default: 0.45)",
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

    display_server = None
    if not is_image and not args.no_ui:
        display_server = LocalDisplayServer(
            port=args.ui_port,
            station_code=args.station_code,
            esp32_connected=False,
        )
        display_server.start()

    # Pada uji 1 gambar, serial hanya aktif jika --serial-port diisi manual (menghindari gerak tidak sengaja)
    use_serial = (not args.no_serial) and (not is_image or args.serial_port != "auto")
    esp_bridge = None
    if use_serial:
        esp_bridge = Esp32SerialBridge(port=args.serial_port, baudrate=args.baudrate)
        if display_server is not None:
            display_server.update_state(
                {"status": "IDLE"},
                station_code=args.station_code,
                esp32_connected=True,
            )

    class_thresholds = {
        "Baterai": args.conf_baterai,
        "PCB": args.conf_pcb,
    }

    try:
        if is_image:
            run_image_inference(
                model,
                src_path,
                conf_threshold=args.conf,
                imgsz=args.imgsz,
                esp_bridge=esp_bridge,
                class_thresholds=class_thresholds,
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
                display_server=display_server,
                class_thresholds=class_thresholds,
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
                display_server=display_server,
                station_code=args.station_code,
                class_thresholds=class_thresholds,
            )
    finally:
        if display_server is not None:
            display_server.stop()
        if esp_bridge is not None:
            esp_bridge.close()


if __name__ == "__main__":
    main()
