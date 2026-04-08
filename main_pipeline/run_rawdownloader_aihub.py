import os
import json
import time
import subprocess
import re
from datetime import datetime, timezone, timedelta
import threading
import sys
import yaml
import zipfile

RAW_DIR = "data/raw"
META_DIR = "data/raw_meta"

os.makedirs(RAW_DIR, exist_ok=True)
os.makedirs(META_DIR, exist_ok=True)


KST = timezone(timedelta(hours=9))

def now_kst():
    return datetime.now(KST).strftime("%H:%M:%S")


def human_size(n):
    if n >= 1024**3:
        return f"{n/1024**3:.2f}GB"
    elif n >= 1024**2:
        return f"{n/1024**2:.2f}MB"
    elif n >= 1024:
        return f"{n/1024:.2f}KB"
    return f"{int(n)}B"

def human(n):
    if n >= 1024**3:
        return f"{n/1024**3:.2f}GB"
    elif n >= 1024**2:
        return f"{n/1024**2:.2f}MB"
    elif n >= 1024:
        return f"{n/1024:.2f}KB"
    return f"{n:.0f}B"

def monitor_aihub_progress(save_path, stop_event, expected_total_bytes=None, interval=2):
    prev_size = 0
    prev_time = time.time()
    start_time = prev_time

    while not stop_event.is_set():
        cur_size, cur_files = get_dir_stats(save_path)
        now = time.time()

        dt = max(now - prev_time, 1e-6)
        speed = (cur_size - prev_size) / dt
        speed = max(speed, 0)   # 음수 속도 방지

        elapsed = now - start_time

        if expected_total_bytes and expected_total_bytes > 0:
            pct = (cur_size / expected_total_bytes) * 100
            pct = min(max(pct, 0.0), 100.0)

            remain = max(expected_total_bytes - cur_size, 0)
            eta = remain / speed if speed > 0 else 0

            if eta > 0:
                eta_h = int(eta) // 3600
                eta_m = (int(eta) % 3600) // 60
                eta_s = int(eta) % 60
                eta_str = f"{eta_h:02d}:{eta_m:02d}:{eta_s:02d}"
            else:
                eta_str = "--:--:--"

            msg = (
                f"\r[{now_kst()}] "
                f"{pct:6.2f}% | "
                f"{human_size(cur_size)} / {human_size(expected_total_bytes)} | "
                f"remain={human_size(remain)} | "
                f"files={cur_files} | "
                f"speed={human_size(speed)}/s | "
                f"ETA={eta_str}"
            )
        else:
            eh = int(elapsed) // 3600
            em = (int(elapsed) % 3600) // 60
            es = int(elapsed) % 60

            msg = (
                f"\r[{now_kst()}] "
                f"downloaded={human_size(cur_size)} | "
                f"files={cur_files} | "
                f"speed={human_size(speed)}/s | "
                f"elapsed={eh:02d}:{em:02d}:{es:02d}"
            )

        sys.stdout.write(msg)
        sys.stdout.flush()

        prev_size = cur_size
        prev_time = now

        if stop_event.wait(interval):
            break

    print()

# =========================
# Config Loader
# =========================
def load_config():
    with open("config/ai_hub.yaml") as f:
        return yaml.safe_load(f)["datasets"]


# =========================
# ENV Loader
# =========================
def load_env():
    if not os.path.exists(".env"):
        raise RuntimeError(".env not found")

    creds = {}
    with open(".env") as f:
        for line in f:
            if "=" in line:
                k, v = line.strip().split("=", 1)
                creds[k] = v

    return creds.get("AIHUB_API_KEY")


# =========================
# Metadata Save
# =========================
def save_metadata(meta_path, meta):
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)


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


def extract_zip_with_progress(zip_path):
    with zipfile.ZipFile(zip_path, "r") as z:

        members = z.infolist()
        total_size = sum(m.file_size for m in members)

        extracted = 0
        start = time.time()

        for m in members:
            z.extract(m, os.path.dirname(zip_path))
            extracted += m.file_size

            pct = (extracted / total_size) * 100 if total_size > 0 else 0

            elapsed = time.time() - start
            speed = extracted / elapsed if elapsed > 0 else 0

            msg = (
                f"\r[{now_kst()}] "
                f"UNZIP {pct:6.2f}% | "
                f"{human(extracted)} / {human(total_size)} | "
                f"speed={human(speed)}/s"
            )

            sys.stdout.write(msg)
            sys.stdout.flush()

    print()

def extract_zips(path):
    # 1) 현재 경로 아래 zip 전부 수집
    zip_files = []
    for root, _, files in os.walk(path):
        for f in files:
            if f.endswith(".zip"):
                zip_files.append(os.path.join(root, f))

    if not zip_files:
        print("[INFO] no zip files found")
        return

    # 2) 전체 unzip 대상 총 용량 계산
    total_uncompressed = 0
    zip_members = {}

    for zp in zip_files:
        try:
            with zipfile.ZipFile(zp, "r") as z:
                members = z.infolist()
                zip_members[zp] = members
                total_uncompressed += sum(m.file_size for m in members)
        except Exception as e:
            print(f"[WARN] cannot read zip: {zp} | {e}")

    if total_uncompressed == 0:
        print("[WARN] total uncompressed size = 0")
        return

    # 3) 전체 기준 진행률로 압축 해제
    extracted_total = 0
    start = time.time()
    extracted_zip_count = 0

    for zp in zip_files:
        members = zip_members.get(zp, [])
        if not members:
            continue

        try:
            with zipfile.ZipFile(zp, "r") as z:
                for m in members:
                    z.extract(m, os.path.dirname(zp))
                    extracted_total += m.file_size

                    pct = (extracted_total / total_uncompressed) * 100
                    elapsed = max(time.time() - start, 1e-6)
                    speed = extracted_total / elapsed
                    remain = max(total_uncompressed - extracted_total, 0)
                    eta = remain / speed if speed > 0 else 0

                    if eta > 0:
                        eta_h = int(eta) // 3600
                        eta_m = (int(eta) % 3600) // 60
                        eta_s = int(eta) % 60
                        eta_str = f"{eta_h:02d}:{eta_m:02d}:{eta_s:02d}"
                    else:
                        eta_str = "--:--:--"

                    msg = (
                        f"\r[{now_kst()}] "
                        f"UNZIP {pct:6.2f}% | "
                        f"{human_size(extracted_total)} / {human_size(total_uncompressed)} | "
                        f"remain={human_size(remain)} | "
                        f"speed={human_size(speed)}/s | "
                        f"ETA={eta_str} | "
                        f"zip={os.path.basename(zp)}"
                    )
                    sys.stdout.write(msg)
                    sys.stdout.flush()

            os.remove(zp)
            extracted_zip_count += 1

        except Exception as e:
            print(f"\n[WARN] unzip failed: {zp} | {e}")

    print()
    print(f"[INFO] extracted zip files: {extracted_zip_count}")
# =========================
# AIHub Download (전체 다운로드)
# =========================
def run_aihub_download(dataset_key, api_key, save_path, expected_total_bytes=None):
    shell_path = os.path.abspath("./aihubshell")

    cmd = [
        shell_path,
        "-mode", "d",
        "-datasetkey", str(dataset_key),
        "-aihubapikey", api_key
    ]

    print(f"[CMD] {' '.join(cmd)}")

    stop_event = threading.Event()
    monitor_thread = threading.Thread(
        target=monitor_aihub_progress,
        args=(save_path, stop_event, expected_total_bytes),
        daemon=True
    )

    try:
        monitor_thread.start()

        process = subprocess.run(
            cmd,
            cwd=save_path,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )

        stop_event.set()
        monitor_thread.join(timeout=1)

        if process.returncode != 0:
            print(f"[FAIL] aihubshell error | returncode={process.returncode}")
            return False

        return True

    except Exception as e:
        stop_event.set()
        monitor_thread.join(timeout=1)
        print(f"[FAIL] subprocess error: {e}")
        return False

# =========================
# Main
# =========================
def run_aihub_downloader(only_dataset=None):

    print("\n===== AIHUB DOWNLOAD START =====\n")

    datasets = load_config()
    api_key = load_env()

    if not api_key:
        raise RuntimeError("AIHUB_API_KEY not found in .env")

    for name, source in datasets.items():
        if only_dataset is not None and name != only_dataset:
            continue
        dataset_key = source.get("dataset_key")
        if not dataset_key:
            print(f"[SKIP] {name} | no dataset_key")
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
                print(f"[SKIP] already uploaded to HF")
                continue

            if (
                meta.get("status") == "completed"
                and os.path.exists(meta.get("download_path", ""))
                and get_dir_stats(meta.get("download_path", ""))[1] > 0
            ):
                print(f"[SKIP] already completed")
                continue

        os.makedirs(save_path, exist_ok=True)

        start_time = time.time()
        KST = timezone(timedelta(hours=9))

        meta = {
            "dataset": name,
            "type": "aihub",
            "dataset_key": dataset_key,

            "download_path": save_path,
            "status": "partial",
            "ready_for_pipeline": False,

            "timestamp_start": datetime.fromtimestamp(start_time, KST).isoformat(),
            "timestamp_end": None,

            "total_size_bytes": 0,
            "file_count": 0
        }

        save_metadata(meta_path, meta)

        # -------------------------
        # 다운로드 실행
        # -------------------------
        expected_total_gb = source.get("expected_total_gb")
        expected_total_bytes = None

        if expected_total_gb is not None:
            expected_total_bytes = float(expected_total_gb) * 1024**3

        ok = run_aihub_download(
            dataset_key=dataset_key,
            api_key=api_key,
            save_path=save_path,
            expected_total_bytes=expected_total_bytes
        )

        extract_zips(save_path)
        # -------------------------
        # stats
        # -------------------------
        total_size, file_count = get_dir_stats(save_path)

        if ok and file_count > 0:
            status = "completed"
            ready = True
        elif ok:
            status = "partial"
            ready = False
        else:
            status = "failed"
            ready = False

        meta.update({
            "status": status,
            "timestamp_end": datetime.now(KST).isoformat(),
            "total_size_bytes": total_size,
            "file_count": file_count,
            "ready_for_pipeline": ready
        })

        save_metadata(meta_path, meta)

        print(
            f"[DONE] {name} | size={total_size/1e9:.2f}GB files={file_count}"
        )

    print("\n===== AIHUB DOWNLOAD COMPLETE =====\n")


if __name__ == "__main__":
    run_aihub_downloader()