# ============================================================
# ToxiCycle-IoT: Multi-Dataset Merge & AI Training (2 Kompartemen)
# Kompartemen Target: 0 = Baterai, 1 = PCB
# Kelompok: PBLIF3-PC04
# ============================================================

import argparse
import os
import random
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

    battery_keywords = [
        "baterai",
        "battery",
        "batteries",
        "powerbank",
        "power_bank",
        "lithium",
        "lipo",
        "accu",
        "9v",
        "9_v",
        "coin_cell",
        "kalempil",
    ]
    pcb_keywords = [
        "pcb",
        "circuit",
        "mainboard",
        "motherboard",
        "resistor",
        "capacitor",
        "diode",
        "heat_sink",
        "ic_chip",
        "inductor",
        "transformer",
        "buck",
        "green_led",
        "red_led",
        "yellow_led",
        "transistor",
    ]

    if name_clean == "aa" or any(k in name_clean for k in battery_keywords):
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


def copy_split_entries(entries, prefix, target_split, output_dir, stats):
    """Copy filtered (image, remapped_lines) pairs into target_split and update stats."""
    dst_img_dir = output_dir / target_split / "images"
    dst_lbl_dir = output_dir / target_split / "labels"

    for img_file, new_lines, class_counts in entries:
        new_name = f"{prefix}_{img_file.stem}"
        shutil.copy2(img_file, dst_img_dir / f"{new_name}{img_file.suffix}")
        with open(dst_lbl_dir / f"{new_name}.txt", "w", encoding="utf-8") as f:
            f.writelines(new_lines)
        stats[target_split]["images"] += 1
        for cls_name, cnt in class_counts.items():
            stats[target_split][cls_name] += cnt


def collect_filtered_entries(img_src, lbl_src, mapping):
    """Read image/label pairs and keep only bounding boxes mapped to Baterai or PCB."""
    entries = []
    for img_file in sorted(img_src.iterdir()):
        if not img_file.is_file():
            continue
        src_txt = lbl_src / f"{img_file.stem}.txt"
        if not src_txt.exists():
            continue

        new_lines = []
        class_counts = {name: 0 for name in FINAL_CLASSES}
        with open(src_txt, "r", encoding="utf-8") as f:
            for raw_line in f:
                parts = raw_line.strip().split()
                if len(parts) >= 5 and parts[0] in mapping:
                    target_idx = mapping[parts[0]]
                    parts[0] = str(target_idx)
                    new_lines.append(" ".join(parts) + "\n")
                    class_counts[FINAL_CLASSES[target_idx]] += 1

        if new_lines:
            entries.append((img_file, new_lines, class_counts))
    return entries


def smart_merge(source_dir, prefix, output_dir, val_split=0.15):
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

    def find_split_dirs(candidates):
        for candidate in candidates:
            cand_img = source_path / candidate / "images"
            cand_lbl = source_path / candidate / "labels"
            if cand_img.exists() and cand_lbl.exists():
                return cand_img, cand_lbl
        return None, None

    train_img, train_lbl = find_split_dirs(["train"])
    valid_img, valid_lbl = find_split_dirs(["valid", "val"])

    if train_img and train_lbl:
        train_entries = collect_filtered_entries(train_img, train_lbl, mapping)
        if valid_img and valid_lbl:
            copy_split_entries(train_entries, prefix, "train", output_dir, stats)
        else:
            # Dataset tidak punya folder valid/: pecah otomatis sebagian data untuk validasi
            rng = random.Random(42)
            shuffled = list(train_entries)
            rng.shuffle(shuffled)
            val_count = max(1, int(len(shuffled) * val_split)) if len(shuffled) > 1 else 0
            copy_split_entries(shuffled[:val_count], prefix, "valid", output_dir, stats)
            copy_split_entries(shuffled[val_count:], prefix, "train", output_dir, stats)

    if valid_img and valid_lbl:
        valid_entries = collect_filtered_entries(valid_img, valid_lbl, mapping)
        copy_split_entries(valid_entries, prefix, "valid", output_dir, stats)

    return stats


def init_output_dataset_dirs(output_dir, clean=False):
    """Prepare clean train/valid image & label directories and return stats accumulator."""
    if clean and output_dir.exists():
        shutil.rmtree(output_dir)

    for split in ("train", "valid"):
        (output_dir / split / "images").mkdir(parents=True, exist_ok=True)
        (output_dir / split / "labels").mkdir(parents=True, exist_ok=True)

    return {
        "train": {"images": 0, "Baterai": 0, "PCB": 0},
        "valid": {"images": 0, "Baterai": 0, "PCB": 0},
    }


def write_final_yaml_and_summary(output_dir, total_stats):
    """Write final 2-class data.yaml and print dataset summary."""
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


def prepare_dataset_from_local(source_dirs, output_dir, clean=False):
    """Filter and merge one or more local YOLOv8 dataset folders into 2 classes (Baterai & PCB)."""
    total_stats = init_output_dataset_dirs(output_dir, clean=clean)

    for idx, src_dir in enumerate(source_dirs, start=1):
        src_path = Path(src_dir).expanduser().resolve()
        if not src_path.exists():
            raise FileNotFoundError(f"Folder dataset lokal tidak ditemukan: {src_path}")
        ds_stats = smart_merge(src_path, f"local{idx}", output_dir)
        for split in ("train", "valid"):
            for key in ("images", "Baterai", "PCB"):
                total_stats[split][key] += ds_stats[split][key]

    return write_final_yaml_and_summary(output_dir, total_stats)


def prepare_dataset(api_key, output_dir, download_dir, clean=False):
    """Download Roboflow datasets, filter to 2 classes (Baterai & PCB), and create data.yaml."""
    from roboflow import Roboflow

    total_stats = init_output_dataset_dirs(output_dir, clean=clean)
    download_dir.mkdir(parents=True, exist_ok=True)

    rf = Roboflow(api_key=api_key)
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

    return write_final_yaml_and_summary(output_dir, total_stats)


def train_model(data_yaml_path, base_model, epochs, imgsz, batch, device, export_format):
    """Train YOLOv8 model and export weights into ai/models/ for Raspberry Pi deployment."""
    from ultralytics import YOLO

    DEFAULT_DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    DEFAULT_RUNS_DIR.mkdir(parents=True, exist_ok=True)
    DEFAULT_MODELS_DIR.mkdir(parents=True, exist_ok=True)

    model_arg = base_model
    if base_model == "yolov8n.pt" and not Path(base_model).exists():
        model_arg = str(DEFAULT_DOWNLOAD_DIR / "yolov8n.pt")

    model = YOLO(model_arg)
    results = model.train(
        data=str(data_yaml_path),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        device=device,
        cache=True,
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
    parser.add_argument("--epochs", type=int, default=20, help="Jumlah epoch training (default: 20)")
    parser.add_argument("--imgsz", type=int, default=416, help="Ukuran gambar input (default: 416)")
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
        "--source-dirs",
        nargs="+",
        default=None,
        help="Satu atau lebih folder dataset YOLOv8 lokal yang akan difilter menjadi 2 kelas (Baterai & PCB)",
    )
    parser.add_argument(
        "--data-yaml",
        default=None,
        help="Gunakan file data.yaml yang sudah ada langsung tanpa merge ulang",
    )
    return parser.parse_args()


def discover_local_datasets(base_dir):
    """Find YOLOv8 dataset directories inside ai/ (containing data.yaml)."""
    ignored_dirs = {"datasets", "downloads", "runs", "models", ".venv", ".venv-train", "__pycache__"}
    found = []
    for entry in sorted(base_dir.iterdir()):
        if entry.is_dir() and entry.name not in ignored_dirs and (entry / "data.yaml").exists():
            found.append(entry)
    return found


def main():
    args = parse_args()

    if args.data_yaml:
        data_yaml_path = Path(args.data_yaml).expanduser().resolve()
        if not data_yaml_path.exists():
            raise FileNotFoundError(f"File data.yaml tidak ditemukan: {data_yaml_path}")
    elif args.source_dirs:
        data_yaml_path = prepare_dataset_from_local(
            source_dirs=args.source_dirs,
            output_dir=DEFAULT_DATASET_DIR,
            clean=args.clean,
        )
    else:
        local_datasets = discover_local_datasets(BASE_DIR)
        if local_datasets and (not args.api_key or args.api_key == "API_KEY_RAHASIA_ANDA"):
            print(f"Dataset lokal terdeteksi otomatis di ai/: {[d.name for d in local_datasets]}")
            data_yaml_path = prepare_dataset_from_local(
                source_dirs=local_datasets,
                output_dir=DEFAULT_DATASET_DIR,
                clean=True if args.clean or not DEFAULT_DATASET_DIR.exists() else False,
            )
        else:
            if not args.api_key or args.api_key == "API_KEY_RAHASIA_ANDA":
                raise SystemExit(
                    "Error: Tidak ada dataset lokal di ai/ dan ROBOFLOW_API_KEY belum diisi.\n"
                    "Letakkan folder dataset YOLOv8 di dalam folder ai/ atau jalankan:\n"
                    "  python3 ai/train.py --source-dirs <folder_dataset_1> <folder_dataset_2>"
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
