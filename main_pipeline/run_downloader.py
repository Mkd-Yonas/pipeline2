import os
import json
from datetime import datetime, UTC
from itertools import islice
from tqdm import tqdm
from datasets.utils.logging import set_verbosity_info

from module.core.source_manager import SourceManager
from module.core.downloader_raw import DownloadCheckpoint, IntegrityValidator
from module.core.downloader import Downloader

set_verbosity_info()
os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"

# =========================
# JSONL writer
# =========================
def append_jsonl(path, data):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, default=str) + "\n")


# =========================
# util
# =========================
def get_line_count(path):
    if not os.path.exists(path):
        return 0
    with open(path, "r", encoding="utf-8") as f:
        return sum(1 for _ in f)


# =========================
# main downloader logic
# =========================
def run_downloader(quota):

    print("\n===== RAW DATA DOWNLOADER START =====\n")

    checkpoint = DownloadCheckpoint()
    integrity = IntegrityValidator()

    source_manager = SourceManager("config/datasets.yaml")
    sources = source_manager.list_sources()

    hf_loader = Downloader()

    for name, source in sources.items():
        domain = source["domain"]

        raw_dir = os.path.join("data/raw", name)
        os.makedirs(raw_dir, exist_ok=True)
  
        safe_name = name.replace("/", "_")
        data_path = os.path.join(raw_dir, f"{safe_name}.jsonl")

        if quota.is_full(domain):
            print(f"[SKIP] {name} (domain {domain} full)")
            continue

        if checkpoint.is_done(name):
            print(f"[SKIP] {name} (already done)")
            continue

        file_lines = get_line_count(data_path)
        start_idx = max(checkpoint.get_index(name), file_lines)

        print(f"\n[INFO] Dataset: {name}")

        try:
            dataset = hf_loader.load_dataset(source)
            total_len = len(dataset)
        except Exception as e:
            print(f"[ERROR] load fail: {e}")
            continue

        total = start_idx

        for i, sample in enumerate(tqdm(dataset, desc="Downloading")):
            if i % 1000 == 0:
                progress = (i / total_len) * 100
                print(f"[{name}] {progress:.2f}% ({i:,}/{total_len:,})")

            if i < start_idx:
                continue

            if quota.is_full(domain):
                print(f"[STOP] {name} (quota reached mid-download)")
                break

            append_jsonl(data_path, sample)
            total += 1
                
            if total % 1000 == 0:
                checkpoint.save(name, total)
                integrity.validate(data_path, name)
            
            if total % 50000 == 0:   # 추가
                print("[STOP] NEXT STEP (500k)")
                break

        status = "done" if total >= total_len else "partial"
        checkpoint.save(name, total, status=status)

        try:
            integrity.validate(data_path, name)
        except Exception as e:
            print(f"[ERROR] integrity: {e}")

        print(f"[DONE] {name} → {total} samples")

    print("\n===== RAW DATA DOWNLOADER COMPLETE =====\n")


if __name__ == "__main__":
    run_downloader(quota=None)