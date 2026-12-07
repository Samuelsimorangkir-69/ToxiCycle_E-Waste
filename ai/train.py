# ============================================================
# ToxiCycle-IoT: Multi-Dataset Merge & AI Training (2 Kompartemen)
# Kompartemen Target: 0 = Baterai, 1 = PCB
# Kelompok: PBLIF3-PC04
# ============================================================

import argparse
import os
import shutil
from pathlib import Path

import yaml


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATASET_DIR = BASE_DIR / "datasets" / "e_waste_2class"
DEFAULT_DOWNLOAD_DIR = BASE_DIR / "downloads"
DEFAULT_RUNS_DIR = BASE_DIR / "runs"
DEFAULT_MODELS_DIR = BASE_DIR / "models"

# 2 Kompartemen Fisik Prototipe ToxiCycle-IoT
FINAL_CLASSES = ["Baterai", "PCB"]

# Sumber dataset Roboflow Universe yang memiliki objek Baterai & PCB
ROBOFLOW_SOURCES = [
    {
        "prefix": "ds1",
        "workspace": "samuel-simorangkir",
        "project": "deteksi-ewaste",
        "version": 1,
    },
    {
        "prefix": "ds2",
        "workspace": "learningcomputervision",
        "project": "pcb-collect",
        "version": 5,
    },
]


def detect_device():
    """Auto-detect CUDA GPU, Apple Silicon MPS, or fallback to CPU."""
    try:
        import torch

        if torch.cuda.is_available():
            return "0"
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return "mps"
    except Exception:
        pass
    return "cpu"


def map_class_name_to_target(name_str):
    """Map source class names into the 2 prototype classes: 0=Baterai, 1=PCB."""
    name_clean = str(name_str).strip().lower().replace("-", "_").replace(" ", "_")

    # Abaikan kelas kompartemen lain yang tidak dipakai pada prototipe 2 kompartemen
    ignored_keywords = ["keyboard", "mouse", "mice", "kabel", "cable", "charger", "adaptor", "adapter"]
    if any(k in name_clean for k in ignored_keywords):
        return None

    battery_keywords = ["baterai", "battery", "batteries", "powerbank", "power_bank", "lithium", "lipo", "accu"]
    pcb_keywords = ["pcb", "circuit", "mainboard", "motherboard"]

    if any(k in name_clean for k in battery_keywords):
        return 0
    if any(k in name_clean for k in pcb_keywords):
        return 1
    return None


def get_class_mapping(dataset_location):
    """Read data.yaml from downloaded Roboflow dataset and build {src_id: target_id}."""
    yaml_path = Path(dataset_location) / "data.yaml"
    if not yaml_path.exists():
        return {}, {}

    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    source_names = data.get("names", [])
    mapping = {}
    matched_names = {}

    items = enumerate(source_names) if isinstance(source_names, list) else source_names.items()
    for idx, name in items:
        target_idx = map_class_name_to_target(name)
        if target_idx is not None:
            mapping[str(idx)] = target_idx
            matched_names[str(name)] = FINAL_CLASSES[target_idx]

    return mapping, matched_names


def smart_merge(source_dir, prefix, output_dir):
    """Copy only images & remapped bounding boxes belonging to Baterai or PCB."""
    source_path = Path(source_dir)
    mapping, matched_names = get_class_mapping(source_path)
    print(f"[{prefix}] Pemetaan kelas dari {source_path.name}: {matched_names or 'tidak ada kelas cocok'}")

    stats = {
        "train": {"images": 0, "Baterai": 0, "PCB": 0},
        "valid": {"images": 0, "Baterai": 0, "PCB": 0},
    }

    if not mapping:
        return stats

    split_candidates = {
        "train": ["train"],
        "valid": ["valid", "val"],
    }

    for target_split, src_split_names in split_candidates.items():
        img_src = None
        lbl_src = None
        for candidate in src_split_names:
            cand_img = source_path / candidate / "images"
            cand_lbl = source_path / candidate / "labels"
            if cand_img.exists() and cand_lbl.exists():
                img_src, lbl_src = cand_img, cand_lbl
                break

        if not img_src or not lbl_src:
            continue

        dst_img_dir = output_dir / target_split / "images"
        dst_lbl_dir = output_dir / target_split / "labels"

        for img_file in sorted(img_src.iterdir()):
            if not img_file.is_file():
                continue
            base_name = img_file.stem
            ext = img_file.suffix
            src_txt = lbl_src / f"{base_name}.txt"
            if not src_txt.exists():
                continue

            new_lines = []
            with open(src_txt, "r", encoding="utf-8") as f:
                for raw_line in f:
                    parts = raw_line.strip().split()
                    if len(parts) >= 5 and parts[0] in mapping:
                        target_idx = mapping[parts[0]]
                        parts[0] = str(target_idx)
                        new_lines.append(" ".join(parts) + "\n")
                        stats[target_split][FINAL_CLASSES[target_idx]] += 1

            # Hanya salin gambar yang benar-benar memiliki label Baterai atau PCB
            if not new_lines:
                continue

            new_name = f"{prefix}_{base_name}"
            shutil.copy2(img_file, dst_img_dir / f"{new_name}{ext}")
            with open(dst_lbl_dir / f"{new_name}.txt", "w", encoding="utf-8") as f:
                f.writelines(new_lines)
            stats[target_split]["images"] += 1

    return stats


def prepare_dataset(api_key, output_dir, download_dir, clean=False):
    """Download Roboflow datasets, filter to 2 classes (Baterai & PCB), and create data.yaml."""
    from roboflow import Roboflow

    if clean and output_dir.exists():
        shutil.rmtree(output_dir)

    for split in ("train", "valid"):
        (output_dir / split / "images").mkdir(parents=True, exist_ok=True)
        (output_dir / split / "labels").mkdir(parents=True, exist_ok=True)

    download_dir.mkdir(parents=True, exist_ok=True)

    rf = Roboflow(api_key=api_key)
    total_stats = {
        "train": {"images": 0, "Baterai": 0, "PCB": 0},
        "valid": {"images": 0, "Baterai": 0, "PCB": 0},
    }

    for src in ROBOFLOW_SOURCES:
        target_dl = download_dir / f"{src['project']}-v{src['version']}"
        dataset = (
            rf.workspace(src["workspace"])
            .project(src["project"])
            .version(src["version"])
            .download("yolov8", location=str(target_dl))
        )
        ds_stats = smart_merge(dataset.location, src["prefix"], output_dir)
        for split in ("train", "valid"):
            for key in ("images", "Baterai", "PCB"):
                total_stats[split][key] += ds_stats[split][key]

    yaml_final = {
        "path": str(output_dir.resolve()),
        "train": "train/images",
        "val": "valid/images",
        "nc": len(FINAL_CLASSES),
        "names": FINAL_CLASSES,
    }
    data_yaml_path = output_dir / "data.yaml"
    with open(data_yaml_path, "w", encoding="utf-8") as f:
        yaml.dump(yaml_final, f, default_flow_style=False, sort_keys=False)

    print("\n=== Ringkasan Dataset 2 Kompartemen (Baterai & PCB) ===")
    for split in ("train", "valid"):
        s = total_stats[split]
        print(f"- {split:5s}: {s['images']} gambar | Baterai: {s['Baterai']} box | PCB: {s['PCB']} box")
    print(f"File konfigurasi: {data_yaml_path}\n")

    return data_yaml_path


def train_model(data_yaml_path, base_model, epochs, imgsz, batch, device, export_format):
    """Train YOLOv8 model and export weights into ai/models/ for Raspberry Pi deployment."""
    from ultralytics import YOLO

    DEFAULT_RUNS_DIR.mkdir(parents=True, exist_ok=True)
    DEFAULT_MODELS_DIR.mkdir(parents=True, exist_ok=True)

    model = YOLO(base_model)
    results = model.train(
        data=str(data_yaml_path),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        device=device,
        project=str(DEFAULT_RUNS_DIR),
        name="ewaste_2class",
        exist_ok=True,
    )

    save_dir = Path(results.save_dir) if hasattr(results, "save_dir") else DEFAULT_RUNS_DIR / "ewaste_2class"
    best_pt = save_dir / "weights" / "best.pt"
    if not best_pt.exists():
        raise FileNotFoundError(f"Bobot best.pt tidak ditemukan di {best_pt}")

    target_pt = DEFAULT_MODELS_DIR / "best.pt"
    shutil.copy2(best_pt, target_pt)
    print(f"Model PyTorch siap pakai disalin ke: {target_pt}")

    if export_format and export_format != "none":
        print(f"Mengekspor model ke format '{export_format}' untuk optimasi Raspberry Pi...")
        exported_path = Path(YOLO(str(target_pt)).export(format=export_format, imgsz=imgsz))
        if exported_path.exists():
            dest_export = DEFAULT_MODELS_DIR / exported_path.name
            if exported_path.resolve() != dest_export.resolve():
                if exported_path.is_dir():
                    if dest_export.exists():
                        shutil.rmtree(dest_export)
                    shutil.copytree(exported_path, dest_export)
                else:
                    shutil.copy2(exported_path, dest_export)
            print(f"Model ekspor Raspberry Pi disimpan di: {dest_export}")


def parse_args():
    parser = argparse.ArgumentParser(
        description="ToxiCycle-IoT: Merge & Training Dataset 2 Kompartemen (Baterai & PCB)"
    )
    parser.add_argument(
        "--api-key",
        default=os.getenv("ROBOFLOW_API_KEY", ""),
        help="Roboflow API Key (atau set environment variable ROBOFLOW_API_KEY)",
    )
    parser.add_argument("--epochs", type=int, default=50, help="Jumlah epoch training (default: 50)")
    parser.add_argument("--imgsz", type=int, default=640, help="Ukuran gambar input (default: 640)")
    parser.add_argument("--batch", type=int, default=16, help="Ukuran batch (default: 16)")
    parser.add_argument("--model", default="yolov8n.pt", help="Base model YOLO (default: yolov8n.pt)")
    parser.add_argument(
        "--device",
        default=None,
        help="Device training ('0' untuk CUDA, 'mps' untuk Mac, 'cpu' untuk CPU; default: auto)",
    )
    parser.add_argument(
        "--export",
        choices=["none", "onnx", "ncnn"],
        default="onnx",
        help="Format ekspor model untuk Raspberry Pi (default: onnx)",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Hapus folder dataset gabungan lama sebelum merge ulang",
    )
    parser.add_argument(
        "--merge-only",
        action="store_true",
        help="Hanya download & gabungkan dataset 2 kompartemen tanpa menjalankan training",
    )
    parser.add_argument(
        "--data-yaml",
        default=None,
        help="Gunakan file data.yaml yang sudah ada (melewati proses download Roboflow)",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    if args.data_yaml:
        data_yaml_path = Path(args.data_yaml).resolve()
        if not data_yaml_path.exists():
            raise FileNotFoundError(f"File data.yaml tidak ditemukan: {data_yaml_path}")
    else:
        if not args.api_key or args.api_key == "API_KEY_RAHASIA_ANDA":
            raise SystemExit(
                "Error: ROBOFLOW_API_KEY belum diisi.\n"
                "Jalankan dengan:\n"
                "  export ROBOFLOW_API_KEY=\"<API_KEY_ANDA>\"\n"
                "  python3 ai/train.py"
            )
        data_yaml_path = prepare_dataset(
            api_key=args.api_key,
            output_dir=DEFAULT_DATASET_DIR,
            download_dir=DEFAULT_DOWNLOAD_DIR,
            clean=args.clean,
        )

    if args.merge_only:
        print("Mode --merge-only selesai. Dataset siap dilatih.")
        return

    device = args.device or detect_device()
    print(f"Memulai training YOLOv8 (2 kelas: {FINAL_CLASSES}) pada device={device}...")
    train_model(
        data_yaml_path=data_yaml_path,
        base_model=args.model,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=device,
        export_format=args.export,
    )


if __name__ == "__main__":
    main()
