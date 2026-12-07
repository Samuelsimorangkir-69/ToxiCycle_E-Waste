# ============================================================
# ToxiCycle-IoT: Inference Raspberry Pi (2 Kompartemen)
# Kompartemen 1: Baterai | Kompartemen 2: PCB
# Rejection Threshold AI Baku = 0.50 (50%) -> Return Tray
# ============================================================

import argparse
import json
import time
from pathlib import Path

import cv2
from ultralytics import YOLO


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_ONNX_MODEL = BASE_DIR / "models" / "best.onnx"
DEFAULT_PT_MODEL = BASE_DIR / "models" / "best.pt"

# Sesuai dokumen penyelarasan perangkat: ambang penolakan baku 0.50 (50%)
DEFAULT_CONF_THRESHOLD = 0.50

COMPARTMENT_ROUTING = {
    "Baterai": {"kompartemen": 1, "kode": "KOMP_1", "label": "Kompartemen 1 (Baterai)"},
    "PCB": {"kompartemen": 2, "kode": "KOMP_2", "label": "Kompartemen 2 (PCB)"},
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
        "Jalankan training dulu (python3 ai/train.py) atau salin best.onnx / best.pt ke folder ai/models/."
    )


def decide_routing(result, conf_threshold=DEFAULT_CONF_THRESHOLD):
    """Return sorting decision for the highest-confidence detection in a frame."""
    boxes = result.boxes
    if boxes is None or len(boxes) == 0:
        return {
            "status": "REJECT",
            "kode_aktuator": "RETURN_TRAY",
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
            "label": "UNKNOWN / BUKAN E-WASTE",
            "kelas": cls_name,
            "confidence": round(best_conf, 4),
        }

    target = COMPARTMENT_ROUTING[cls_name]
    return {
        "status": "VALID",
        "kode_aktuator": target["kode"],
        "kompartemen": target["kompartemen"],
        "label": target["label"],
        "kelas": cls_name,
        "confidence": round(best_conf, 4),
    }


def run_image_inference(model, image_path, conf_threshold, imgsz):
    results = model.predict(source=str(image_path), imgsz=imgsz, conf=0.25, verbose=False)
    decision = decide_routing(results[0], conf_threshold=conf_threshold)
    print(json.dumps(decision, ensure_ascii=False))
    return decision


def run_camera_inference(model, source, conf_threshold, imgsz, headless, interval_sec):
    cap_source = int(source) if str(source).isdigit() else source
    cap = cv2.VideoCapture(cap_source)
    if not cap.isOpened():
        raise RuntimeError(f"Gagal membuka kamera/sumber video: {source}")

    print(
        f"Deteksi aktif (source={source}, conf_threshold={conf_threshold:.2f}, "
        f"headless={headless}). Tekan Ctrl+C / 'q' untuk berhenti."
    )

    last_log_time = 0.0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            results = model.predict(source=frame, imgsz=imgsz, conf=0.25, verbose=False)
            decision = decide_routing(results[0], conf_threshold=conf_threshold)

            now = time.time()
            if now - last_log_time >= interval_sec:
                print(json.dumps(decision, ensure_ascii=False), flush=True)
                last_log_time = now

            if not headless:
                annotated = results[0].plot()
                color = (0, 200, 83) if decision["status"] == "VALID" else (0, 0, 255)
                banner = f"{decision['label']} ({decision['confidence']*100:.1f}%)"
                cv2.putText(
                    annotated,
                    banner,
                    (16, 36),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    color,
                    2,
                )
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
        description="ToxiCycle-IoT: Deteksi E-Waste 2 Kompartemen (Baterai & PCB) untuk Raspberry Pi"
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
    return parser.parse_args()


def main():
    args = parse_args()
    model_path = resolve_model_path(args.model)
    print(f"Memuat model: {model_path}")
    model = YOLO(str(model_path), task="detect")

    src_path = Path(args.source)
    image_exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    if src_path.exists() and src_path.suffix.lower() in image_exts:
        run_image_inference(model, src_path, conf_threshold=args.conf, imgsz=args.imgsz)
    else:
        run_camera_inference(
            model,
            source=args.source,
            conf_threshold=args.conf,
            imgsz=args.imgsz,
            headless=args.headless,
            interval_sec=args.interval,
        )


if __name__ == "__main__":
    main()
