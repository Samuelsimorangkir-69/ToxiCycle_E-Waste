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
DEFAULT_CONF_THRESHOLD = 0.50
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


def parse_esp32_telemetry_line(line):
    """Parse 'DATA | K1: 32.0cm, 150.0g || K2: 45.0cm, 220.0g' into Supabase API payload."""
    if not line.startswith("DATA |"):
        return None

    compartments = []
    for slot_num, key in ((1, "K1"), (2, "K2")):
        pattern = rf"{key}:\s*(ERR\s*\[SENSOR_ERROR\]|[-+]?\d+(?:\.\d+)?cm),\s*([-+]?\d+(?:\.\d+)?)g(\s*\[PENUH\])?"
        match = re.search(pattern, line)
        if not match:
            continue

        dist_token = match.group(1)
        weight_grams = max(0.0, float(match.group(2)))
        is_full = bool(match.group(3))

        if "ERR" in dist_token:
            ultrasonic_cm = -1.0
        else:
            ultrasonic_cm = float(dist_token.replace("cm", "").strip())

        compartments.append(
            {
                "slot_number": slot_num,
                "ultrasonic_cm": ultrasonic_cm,
                "weight_grams": round(weight_grams, 2),
                "is_full": is_full,
            }
        )

    return compartments or None


def post_to_api(api_url, device_key, payload):
    """Send detection or 3-minute telemetry JSON to Next.js /api/telemetry asynchronously."""
    if not api_url:
        return

    def _send():
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if device_key:
            headers["x-device-key"] = device_key

        req = urllib.request.Request(api_url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                if resp.status >= 400:
                    print(f"[API] HTTP {resp.status} saat mengirim ke {api_url}", flush=True)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"[API] Gagal mengirim ke database API (mode offline aman): {exc}", flush=True)

    threading.Thread(target=_send, daemon=True).start()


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
        ready = False
        deadline = time.time() + 4.5
        while time.time() < deadline:
            line = self._readline_nonempty()
            if line and ("SELURUH SISTEM SIAP" in line or line.startswith("DATA |")):
                ready = True
                break
        self.conn.reset_input_buffer()
        if ready:
            print("ESP32 siap menerima perintah pemilahan ('1'=Baterai, '2'=PCB, '0'=Return Tray).")
        else:
            print(
                "[INFO] ESP32 terhubung. Jika belum merespons perintah, pastikan firmware pbl-if04/src/main.cpp (115200 baud) sudah di-upload."
            )

    def _readline_nonempty(self):
        if not self.conn.is_open:
            return None
        raw = self.conn.readline()
        if not raw:
            return None
        text = raw.decode("utf-8", errors="ignore").strip()
        return text or None

    def poll_telemetry(self, print_log=False):
        """Drain available serial lines and return any newly received DATA lines."""
        new_lines = []
        while self.conn.in_waiting > 0:
            line = self._readline_nonempty()
            if not line:
                break
            if line.startswith("DATA |"):
                self.last_telemetry = line
                new_lines.append(line)
                if print_log:
                    print(f"[ESP32] {line}", flush=True)
        return new_lines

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
        ok, buf = cv2.imencode(".jpg", bgr_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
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

    def get_latest_jpeg(self):
        with self._lock:
            return self._latest_jpeg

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


def run_image_inference(model, image_path, conf_threshold, imgsz, esp_bridge=None):
    results = model.predict(source=str(image_path), imgsz=imgsz, conf=0.25, verbose=False)
    decision = decide_routing(results[0], conf_threshold=conf_threshold)
    print(json.dumps(decision, ensure_ascii=False))
    if esp_bridge is not None:
        esp_bridge.send_command_and_wait(decision["serial_cmd"])
    return decision


def _try_open_cam_index(cam_idx):
    """Attempt to open a camera index using V4L2 first and verify a test frame can be read."""
    v4l2_backend = getattr(cv2, "CAP_V4L2", None)
    backends = [v4l2_backend, None] if v4l2_backend is not None else [None]
    for backend in backends:
        cap = cv2.VideoCapture(cam_idx) if backend is None else cv2.VideoCapture(cam_idx, backend)
        if not cap.isOpened():
            cap.release()
            continue
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        ok, _ = cap.read()
        if ok:
            return cap
        cap.release()
    return None


def open_video_capture(source):
    """Open webcam/video source, auto-scanning /dev/video* indices if default index 0 shifted."""
    if str(source).isdigit():
        cam_idx = int(source)
        cap = _try_open_cam_index(cam_idx)
        if cap is not None:
            return cap

        # Jika index 0 tergeser setelah USB webcam reconnect (mis. pindah ke /dev/video2), cari otomatis
        if cam_idx == 0:
            for alt_idx in range(1, 9):
                dev_path = Path(f"/dev/video{alt_idx}")
                if dev_path.parent.exists() and not dev_path.exists():
                    continue
                alt_cap = _try_open_cam_index(alt_idx)
                if alt_cap is not None:
                    print(f"[INFO] Kamera ditemukan otomatis di /dev/video{alt_idx}.", flush=True)
                    return alt_cap
        return cv2.VideoCapture(cam_idx)
    return cv2.VideoCapture(source)


def extract_overlay_boxes(result, conf_threshold=DEFAULT_CONF_THRESHOLD):
    """Extract lightweight bounding box tuples so the live stream renders smoothly at full FPS."""
    overlay = []
    boxes = result.boxes
    if boxes is None or len(boxes) == 0:
        return overlay

    for i in range(len(boxes)):
        conf = float(boxes.conf[i].item())
        cls_id = int(boxes.cls[i].item())
        cls_name = result.names.get(cls_id, str(cls_id))
        x1, y1, x2, y2 = [int(v) for v in boxes.xyxy[i].tolist()]
        is_valid = conf >= conf_threshold and cls_name in COMPARTMENT_ROUTING
        color = (0, 200, 83) if is_valid else (0, 60, 255)
        overlay.append((x1, y1, x2, y2, f"{cls_name} {conf * 100:.0f}%", color))
    return overlay


def draw_overlay_boxes(frame, overlay_boxes):
    """Draw cached bounding boxes onto a live camera frame without blocking capture."""
    if not overlay_boxes:
        return frame
    drawn = frame.copy()
    for x1, y1, x2, y2, text, color in overlay_boxes:
        cv2.rectangle(drawn, (x1, y1), (x2, y2), color, 2)
        cv2.putText(
            drawn,
            text,
            (x1, max(22, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            color,
            2,
        )
    return drawn


class AsyncCameraStream:
    """Dedicated capture thread so LCD video feed stays smooth (~25-30 FPS) during AI & servo runs."""

    def __init__(self, source, display_server=None):
        self.source = source
        self.display_server = display_server
        self.cap = open_video_capture(source)
        if not self.cap.isOpened():
            raise RuntimeError(f"Gagal membuka kamera/sumber video: {source}")

        self._lock = threading.Lock()
        self._running = True
        self._failed = False
        self._latest_frame = None
        self._frame_id = 0
        self._overlay_boxes = []
        self._overlay_expire = 0.0
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()

    def set_overlay(self, boxes, ttl_sec=0.8):
        with self._lock:
            self._overlay_boxes = boxes
            self._overlay_expire = time.time() + ttl_sec

    def get_latest_frame(self):
        with self._lock:
            return self._frame_id, None if self._latest_frame is None else self._latest_frame.copy(), self._failed

    def _capture_loop(self):
        read_failures = 0
        last_stream_push = 0.0
        while self._running:
            ok, frame = self.cap.read()
            if not ok:
                read_failures += 1
                if read_failures <= 3:
                    print(
                        f"[PERINGATAN] Koneksi kamera terputus sementara (percobaan ulang {read_failures}/3)...",
                        flush=True,
                    )
                    self.cap.release()
                    time.sleep(1.5)
                    self.cap = open_video_capture(self.source)
                    continue
                print(
                    "[ERROR] Kamera terputus (periksa kabel/daya USB Raspberry Pi, jangan colok beban servo besar dari USB Pi).",
                    flush=True,
                )
                with self._lock:
                    self._failed = True
                break

            read_failures = 0
            now = time.time()
            with self._lock:
                self._latest_frame = frame
                self._frame_id += 1
                boxes = self._overlay_boxes if now <= self._overlay_expire else []

            if self.display_server is not None and (now - last_stream_push >= 0.04):
                self.display_server.update_frame(draw_overlay_boxes(frame, boxes))
                last_stream_push = now

    def stop(self):
        self._running = False
        if self._thread.is_alive():
            self._thread.join(timeout=1.5)
        if self.cap is not None:
            self.cap.release()


def run_camera_inference(
    model,
    source,
    conf_threshold,
    imgsz,
    headless,
    interval_sec,
    esp_bridge=None,
    stable_frames=5,
    cooldown_sec=2.0,
    idle_diff=0.14,
    show_esp_log=False,
    api_url="",
    device_key="",
    station_code="TC-PBL-01",
    display_server=None,
):
    cam_stream = AsyncCameraStream(source, display_server=display_server)

    print(
        f"Deteksi aktif (source={source}, conf_threshold={conf_threshold:.2f}, "
        f"stable_frames={stable_frames}, idle_diff={idle_diff:.2f}, "
        f"esp32={'AKTIF' if esp_bridge else 'OFF'}, db_api={'AKTIF' if api_url else 'OFF'}, "
        f"lcd_ui={'http://127.0.0.1:' + str(display_server.port) if display_server else 'OFF'}, "
        f"headless={headless}). Tekan Ctrl+C / 'q' untuk berhenti."
    )

    tray_detector = TrayOccupancyDetector(diff_ratio_threshold=idle_diff)
    warmup_remaining = 8
    pending_cmd = None
    stable_count = 0
    last_log_time = 0.0
    hold_display_until = 0.0
    last_seen_frame_id = -1
    awaiting_clear = False
    idle_clear_count = 0
    last_db_post_time = 0.0
    min_db_post_interval = 5.0
    reject_stable_frames = max(stable_frames + 3, 8)

    try:
        while True:
            frame_id, frame, cam_failed = cam_stream.get_latest_frame()
            if cam_failed:
                break
            if frame is None or frame_id == last_seen_frame_id:
                time.sleep(0.015)
                continue
            last_seen_frame_id = frame_id

            if esp_bridge is not None:
                telemetry_lines = esp_bridge.poll_telemetry(print_log=show_esp_log)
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

            if warmup_remaining > 0:
                tray_detector.check_occupied(frame)
                warmup_remaining -= 1
                continue

            results = model.predict(source=frame, imgsz=imgsz, conf=0.25, verbose=False)
            decision = decide_routing(results[0], conf_threshold=conf_threshold)
            cam_stream.set_overlay(extract_overlay_boxes(results[0], conf_threshold=conf_threshold))
            occupied, diff_ratio = tray_detector.check_occupied(frame)

            # Bedakan antara tray kosong (IDLE) vs benda non-elektronik (REJECT -> Return Tray).
            # REJECT hanya dipicu jika area tray benar-benar terisi (occupied=True) agar pantulan cahaya
            # atau noise confidence rendah (< 0.50) saat tray kosong tidak mengirim spam ke database.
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

            now = time.time()

            # Anti-spam latch: setelah 1x eksekusi/kirim DB, tunggu tray kembali kosong (IDLE 3 frame)
            # sebelum mendeteksi objek berikutnya (mencegah kirim berulang tiap ~4 detik saat objek masih di tray).
            if awaiting_clear:
                if candidate_cmd is None:
                    idle_clear_count += 1
                    if idle_clear_count >= 3:
                        awaiting_clear = False
                        idle_clear_count = 0
                        pending_cmd = None
                        stable_count = 0
                else:
                    idle_clear_count = 0
                if now - last_log_time >= interval_sec:
                    print(
                        json.dumps(
                            {
                                "status": "WAIT_CLEAR",
                                "label": "MENUNGGU TRAY KOSONG SEBELUM DETEKSI BERIKUTNYA",
                            },
                            ensure_ascii=False,
                        ),
                        flush=True,
                    )
                    last_log_time = now
                if display_server is not None and now >= hold_display_until and candidate_cmd is None:
                    display_server.update_state(
                        state_output,
                        station_code=station_code,
                        esp32_connected=esp_bridge is not None,
                    )
                if not headless:
                    cv2.imshow("ToxiCycle-IoT (2 Kompartemen: Baterai & PCB)", results[0].plot())
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break
                continue

            if candidate_cmd is not None and candidate_cmd == pending_cmd:
                stable_count += 1
            elif candidate_cmd is not None:
                pending_cmd = candidate_cmd
                stable_count = 1
            else:
                pending_cmd = None
                stable_count = 0

            if now - last_log_time >= interval_sec:
                print(json.dumps(state_output, ensure_ascii=False), flush=True)
                last_log_time = now

            if display_server is not None and (state_output["status"] != "IDLE" or now >= hold_display_until):
                display_server.update_state(
                    state_output,
                    station_code=station_code,
                    esp32_connected=esp_bridge is not None,
                )

            required_frames = stable_frames if candidate_cmd in ("1", "2") else reject_stable_frames
            if candidate_cmd is not None and stable_count >= required_frames:
                if display_server is not None:
                    display_server.update_state(
                        state_output,
                        station_code=station_code,
                        esp32_connected=esp_bridge is not None,
                    )
                    hold_display_until = time.time() + 4.5
                if api_url and (time.time() - last_db_post_time >= min_db_post_interval):
                    post_to_api(
                        api_url,
                        device_key,
                        {
                            "event_type": "detection",
                            "station_code": station_code,
                            **state_output,
                        },
                    )
                    last_db_post_time = time.time()
                if esp_bridge is not None:
                    print(
                        f"[AKSI] Mengirim perintah '{candidate_cmd}' -> {state_output['label']} "
                        f"(conf={state_output.get('confidence', 0):.2f})",
                        flush=True,
                    )
                    esp_bridge.send_command_and_wait(candidate_cmd)
                    time.sleep(cooldown_sec)
                    tray_detector.reset()
                    warmup_remaining = 6
                    awaiting_clear = False
                else:
                    # Tanpa ESP32, objek tetap di depan kamera: tahan hingga objek disingkirkan
                    awaiting_clear = True
                    idle_clear_count = 0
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
        cam_stream.stop()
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
        default=5,
        help="Jumlah frame konsisten sebelum servo ESP32 dipicu (default: 5)",
    )
    parser.add_argument(
        "--cooldown",
        type=float,
        default=2.0,
        help="Jeda detik setelah siklus servo selesai sebelum deteksi ulang (default: 2.0)",
    )
    parser.add_argument(
        "--idle-diff",
        type=float,
        default=0.14,
        help="Sensitivitas perubahan piksel untuk mendeteksi benda non-elektronik di tray (default: 0.14)",
    )
    parser.add_argument(
        "--show-esp-log",
        action="store_true",
        help="Tampilkan telemetri sensor Ultrasonik & Load Cell dari ESP32 di terminal",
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
        default=int(os.getenv("TOXICYCLE_UI_PORT", DEFAULT_UI_PORT)),
        help="Port web display lokal untuk LCD 7-inch Raspberry Pi (default: 8080)",
    )
    parser.add_argument(
        "--no-ui",
        action="store_true",
        help="Nonaktifkan server web display lokal untuk LCD 7-inch",
    )
    return parser.parse_args()


def main():
    args = parse_args()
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

    esp_bridge = None
    try:
        model_path = resolve_model_path(args.model)
        print(f"Memuat model: {model_path}")
        model = YOLO(str(model_path), task="detect")

        # Pada uji 1 gambar, serial hanya aktif jika --serial-port diisi manual (menghindari gerak tidak sengaja)
        use_serial = (not args.no_serial) and (not is_image or args.serial_port != "auto")
        if use_serial:
            esp_bridge = Esp32SerialBridge(port=args.serial_port, baudrate=args.baudrate)
            if display_server is not None:
                display_server.update_state(
                    {"status": "IDLE"},
                    station_code=args.station_code,
                    esp32_connected=True,
                )

        if is_image:
            run_image_inference(
                model,
                src_path,
                conf_threshold=args.conf,
                imgsz=args.imgsz,
                esp_bridge=esp_bridge,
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
                api_url=args.api_url,
                device_key=args.device_key,
                station_code=args.station_code,
                display_server=display_server,
            )
    finally:
        if display_server is not None:
            display_server.stop()
        if esp_bridge is not None:
            esp_bridge.close()


if __name__ == "__main__":
    main()
