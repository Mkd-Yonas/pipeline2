import os
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
os.environ["HF_HOME"] = "data/hf_cache"

# .env에서 HF_TOKEN 로드
from dotenv import load_dotenv
load_dotenv(dotenv_path=".env")
hf_token = os.getenv("HF_TOKEN")
if hf_token:
    os.environ["HUGGING_FACE_HUB_TOKEN"] = hf_token

import json
import time
from datetime import datetime, timezone, timedelta
import threading
import shutil
import sys

from huggingface_hub import snapshot_download, hf_hub_download
import yaml

RAW_DIR = "data/raw"
META_DIR = "data/raw_meta"

os.makedirs(RAW_DIR, exist_ok=True)
os.makedirs(META_DIR, exist_ok=True)

from huggingface_hub import list_repo_files, list_repo_tree

def get_total_files(repo_id):
    files = list_repo_files(repo_id=repo_id, repo_type="dataset")
    return len(files)

def count_downloaded_files(path):
    count = 0
    for _, _, files in os.walk(path):
        for f in files:
            if f.endswith(".parquet") or f.endswith(".json") or f.endswith(".jsonl") or f.endswith(".gz") or f.endswith(".zst") or f.endswith(".xz") or f.endswith(".arrow") or f.endswith(".txt"):
                count += 1
    return count

def monitor_progress(repo_id, save_path, stop_event, total_override=None):

    total_files = total_override if total_override is not None else get_total_files(repo_id)

    start_time = time.time()
    prev_count = 0
    prev_time = start_time

    while not stop_event.is_set():

        current = count_downloaded_files(save_path)

        # 진행률
        progress = (current / total_files) * 100 if total_files > 0 else 0

        # 속도 계산 (files/sec)
        now = time.time()
        dt = now - prev_time

        if dt > 0:
            speed = (current - prev_count) / dt
        else:
            speed = 0

        prev_count = current
        prev_time = now

        # 경과 시간
        elapsed = int(now - start_time)
        h = elapsed // 3600
        m = (elapsed % 3600) // 60
        s = elapsed % 60

        # 출력
        sys.stdout.write(
            f"\r[{repo_id}] {current}/{total_files} ({progress:.1f}%) "
            f"| {speed:.2f} it/s | elapsed {h:02d}:{m:02d}:{s:02d}"
        )
        sys.stdout.flush()

        # interruptible sleep
        if stop_event.wait(1):
            break

    print()
# =========================
# Config Loader
# =========================
def load_config():
    with open("config/datasets.yaml") as f:
        return yaml.safe_load(f)["datasets"]


def load_pipeline_config():
    with open("config/pipeline_config.yaml") as f:
        return yaml.safe_load(f)


# =========================
# File Selection by Size Limit
# =========================
def select_files_within_limit(repo_id, max_size_bytes, config=None):
    """
    HF 레포 파일 목록 + 사이즈 조회 후 max_size_bytes 안에서 받을 파일 선택.
    config가 있으면 해당 config 디렉토리만 필터링.
    제한 없고 config도 없으면 None 반환 (전체 다운).
    """
    has_config = config and config != "None"

    if max_size_bytes is None:
        return None

    try:
        print(f"[INFO] Fetching file list from {repo_id} ...")
        items = list(list_repo_tree(repo_id=repo_id, repo_type="dataset", recursive=True))
    except Exception as e:
        print(f"[WARN] Could not fetch file tree: {e} — downloading all files")
        return None

    # 데이터 파일만 (parquet, json, jsonl, csv, txt, gz)
    data_exts = (".parquet", ".json", ".jsonl", ".csv", ".txt", ".gz", ".zst", ".xz", ".arrow")
    data_files = [
        item for item in items
        if hasattr(item, "size") and item.path.endswith(data_exts)
    ]

    # config 필터링: config 이름으로 시작하는 경로만
    if has_config:
        data_files = [
            item for item in data_files
            if item.path.startswith(f"{config}/") or item.path.startswith(f"data/{config}/")
        ]
        print(f"[INFO] Config filter '{config}': {len(data_files)} files")

        # list_repo_tree가 재귀적으로 파일을 못 가져온 경우 glob 패턴으로 fallback
        if len(data_files) == 0:
            print(f"[INFO] Tree returned 0 files for '{config}', falling back to glob patterns")
            return [f"{config}/*", f"data/{config}/*"]

    if max_size_bytes is None:
        return [item.path for item in data_files]

    total_repo_size = sum(item.size for item in data_files if item.size)

    if total_repo_size <= max_size_bytes:
        print(f"[INFO] Total size {total_repo_size/1e9:.1f}GB ≤ limit {max_size_bytes/1e9:.0f}GB — downloading all")
        return [item.path for item in data_files] if has_config else None

    print(f"[INFO] Total size {total_repo_size/1e9:.1f}GB > limit {max_size_bytes/1e9:.0f}GB — selecting files within limit")

    # 파일 순서대로 누적 사이즈 체크
    selected = []
    cumulative = 0
    for item in data_files:
        size = item.size or 0
        if cumulative + size > max_size_bytes:
            break
        selected.append(item.path)
        cumulative += size

    print(f"[INFO] Selected {len(selected)}/{len(data_files)} files ({cumulative/1e9:.1f}GB)")
    return selected


# =========================
# Directory Stats
# =========================
def get_dir_stats(path):
    total_size = 0
    file_count = 0

    for root, _, files in os.walk(path):
        for f in files:
            fp = os.path.join(root, f)
            if os.path.exists(fp):
                total_size += os.path.getsize(fp)
                file_count += 1

    return total_size, file_count


def clear_hf_cache(cache_dir):
    if os.path.exists(cache_dir):
        print(f"[INFO] Removing HF cache: {cache_dir}")
        shutil.rmtree(cache_dir)

# =========================
# Metadata Save
# =========================
def save_metadata(meta_path, meta):
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)


# =========================
# README
# =========================
def download_readme(dataset_name, save_dir):
    try:
        path = hf_hub_download(
            repo_id=dataset_name,
            filename="README.md",
            repo_type="dataset"
        )

        target = os.path.join(save_dir, "README.md")

        with open(path, "r", encoding="utf-8") as src:
            with open(target, "w", encoding="utf-8") as dst:
                dst.write(src.read())

        return target
    except Exception:
        return None


# =========================
# Main Downloader
# =========================
def run_raw_downloader(only_dataset=None):

    print("\n===== HUGGING FACE RAW DOWNLOAD START =====\n")

    datasets = load_config()
    pipeline_cfg = load_pipeline_config()
    max_size_bytes = pipeline_cfg.get("download", {}).get("max_size_bytes", None)

    for name, source in datasets.items():
        if only_dataset is not None and name != only_dataset:
            continue
        if source.get("type") != "hugg":
            print(f"[SKIP] AI Hub data: {name}")
            continue

        hf_name = source.get("hf_name")
        if not hf_name:
            continue

        safe_name = name.replace("/", "_")

        save_path = os.path.join(RAW_DIR, safe_name)
        meta_path = os.path.join(META_DIR, f"{safe_name}.json")

        print(f"\n[DATASET] {name}")

        # -------------------------
        # 기존 metadata 확인
        # -------------------------
        if os.path.exists(meta_path):
            with open(meta_path, "r") as f:
                meta = json.load(f)

            if meta.get("status") == "uploaded":
                print(f"[SKIP] already uploaded to HF: {name}")
                continue

            if meta.get("status") == "completed" and os.path.exists(meta.get("download_path", "")):
                print(f"[SKIP] already completed: {name}")
                continue

        os.makedirs(save_path, exist_ok=True)

        start_time = time.time()
        KST = timezone(timedelta(hours=9))

        meta = {
            "dataset": name,
            "hf_name": hf_name,
            "config": source.get("config"),
            "split": source.get("split"),
            "domain": source.get("domain"),

            "download_path": save_path,
            "status": "partial",
            "ready_for_pipeline": False,

            "timestamp_start": datetime.fromtimestamp(start_time, KST).isoformat(),
            "timestamp_end": None,

            "total_size_bytes": 0,
            "file_count": 0,
            "readme_path": None
        }

        save_metadata(meta_path, meta)

        # -------------------------
        # 다운로드 (resume 가능)
        # -------------------------

        # 사이즈 제한 + config 필터 체크
        config = source.get("config")
        files_pattern = source.get("files_pattern")
        total_override = None
        if files_pattern:
            allow_patterns = [files_pattern]
            # files_pattern 사용 시 실제 받을 파일 수 계산
            try:
                items = list(list_repo_tree(repo_id=hf_name, repo_type="dataset", recursive=True))
                import fnmatch
                total_override = sum(1 for item in items if hasattr(item, "path") and fnmatch.fnmatch(item.path, files_pattern))
                print(f"[INFO] files_pattern '{files_pattern}': {total_override} files")
            except Exception:
                pass
        else:
            allow_patterns = select_files_within_limit(hf_name, max_size_bytes, config=config)

        print("[INFO] snapshot_download")
        # -------------------------
        # partial 상태 기록
        # -------------------------
        stop_event = threading.Event()
        success = False
        interrupted = False

        monitor_thread = threading.Thread(
            target=monitor_progress,
            args=(hf_name, save_path, stop_event),
            kwargs={"total_override": total_override},
            daemon=True
        )

        monitor_thread.start()

        try:
            snapshot_download(
                repo_id=hf_name,
                repo_type="dataset",
                local_dir=save_path,
                tqdm_class=None,
                allow_patterns=allow_patterns
            )

            success = True
        except KeyboardInterrupt:
            print("\n[INTERRUPTED] Download stopped by user")
            interrupted = True
        finally:
            stop_event.set()
            monitor_thread.join(timeout=1)

        # -------------------------
        # stats 계산
        # -------------------------
        total_size, file_count = get_dir_stats(save_path)

        # -------------------------
        # README 저장
        # -------------------------
        readme_path = download_readme(hf_name, save_path)

        # -------------------------
        # metadata 업데이트
        # -------------------------
        if interrupted:
            meta.update({
                "status": "partial",
                "ready_for_pipeline": False
            })
            save_metadata(meta_path, meta)
            break

        if success:
            meta.update({
            "status": "completed",
            "timestamp_end": datetime.now(KST).isoformat(),
            "total_size_bytes": total_size,
            "file_count": file_count,
            "readme_path": readme_path,
            "ready_for_pipeline": True 
            })
        else:
            meta.update({
                "status": "partial",
                "ready_for_pipeline": False
            })

        save_metadata(meta_path, meta)

        print(f"[DONE] {name} | size={total_size/1e9:.2f}GB files={file_count}")

    clear_hf_cache("data/hf_cache")

    print("\n===== RAW DOWNLOAD COMPLETE =====\n")


if __name__ == "__main__":
    run_raw_downloader()