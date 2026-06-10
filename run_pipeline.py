"""
Pipeline v2 진입점

흐름 (데이터셋별 순차):
  [Dataset A]
    Stage 0   : Raw 다운로드 (HuggingFace / AIHub)
    Phase 1   : Raw → Normalize → MinHash → Bucket (병렬)
    Phase 2   : Bucket → Filter → Dedup → Shard (병렬)
  [Dataset B] ...

Usage:
  python run_pipeline.py                        # 전체 실행
  python run_pipeline.py --dataset fineweb      # 특정 데이터셋만
  python run_pipeline.py --from fineweb         # 특정 데이터셋부터
"""

import argparse
import json
import os
import subprocess
import sys
import yaml
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))


# ── Tee Logger ─────────────────────────────────────────────────────────────────
class Tee:
    def __init__(self, *files):
        self.files = files

    def write(self, data):
        for f in self.files:
            f.write(data)
            f.flush()

    def flush(self):
        for f in self.files:
            f.flush()


@contextmanager
def stage_logger(stage_name):
    log_dir = os.path.join("logs", stage_name)
    os.makedirs(log_dir, exist_ok=True)
    ts = datetime.now(KST).strftime("%Y%m%d_%H%M%S")
    log_path = os.path.join(log_dir, f"log_{ts}.txt")

    orig_out, orig_err = sys.stdout, sys.stderr
    with open(log_path, "w", encoding="utf-8") as f:
        sys.stdout = Tee(orig_out, f)
        sys.stderr = Tee(orig_err, f)
        try:
            yield
        finally:
            sys.stdout = orig_out
            sys.stderr = orig_err
    print(f"[LOG] {stage_name} → {log_path}")


# ── Config ────────────────────────────────────────────────────────────────────
def load_datasets():
    with open("config/datasets.yaml") as f:
        return yaml.safe_load(f)["datasets"]


# ── Progress ───────────────────────────────────────────────────────────────────
PROGRESS_PATH = "checkpoint/v2/pipeline_progress.json"


def _load_progress():
    if os.path.exists(PROGRESS_PATH):
        try:
            with open(PROGRESS_PATH) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def _save_progress(progress):
    os.makedirs(os.path.dirname(PROGRESS_PATH), exist_ok=True)
    tmp = PROGRESS_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(progress, f, indent=2)
    os.replace(tmp, PROGRESS_PATH)


def _is_done(progress, name, stage):
    return progress.get(name, {}).get(stage) == "done"


def _mark(progress, name, stage, status):
    if name not in progress:
        progress[name] = {}
    progress[name][stage] = status
    _save_progress(progress)


# ── Stage 0: Download ──────────────────────────────────────────────────────────
def run_stage0(only_dataset=None):
    print("\n[Stage0] Download START\n")
    from main_pipeline.run_rawdownloader import run_raw_downloader as hf_run
    hf_run(only_dataset=only_dataset)

    from main_pipeline.run_rawdownloader_aihub import run_aihub_downloader as aihub_run
    aihub_run(only_dataset=only_dataset)
    print("\n[Stage0] Download DONE\n")


# ── Phase 1 + 2 (v2) ──────────────────────────────────────────────────────────
def run_v2(only_dataset=None):
    from main_pipeline.phase1_pipeline import run as phase1_run
    from main_pipeline.phase2_pipeline import run as phase2_run
    phase1_run(only_dataset=only_dataset)
    phase2_run(only_dataset=only_dataset)


# ── Daily Report ───────────────────────────────────────────────────────────────
def run_daily_report():
    subprocess.run(
        [sys.executable, "scripts/daily_report.py", "--save"],
        check=False,
    )


# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Pipeline v2")
    parser.add_argument("--dataset", default=None, help="특정 데이터셋만 실행")
    parser.add_argument("--from", dest="from_dataset", default=None,
                        help="이 데이터셋부터 실행 (이전은 skip)")
    parser.add_argument("--skip-download", action="store_true",
                        help="Stage0 다운로드 건너뜀")
    args = parser.parse_args()

    print("\n===== Pipeline v2 START =====\n")

    datasets = load_datasets()
    progress = _load_progress()

    # --from 옵션: 해당 데이터셋 이전은 모두 skip
    skip_until = args.from_dataset
    reached = (skip_until is None)

    for name, ds_cfg in datasets.items():
        if args.dataset and name != args.dataset:
            continue

        if not reached:
            if name == skip_until:
                reached = True
            else:
                print(f"[SKIP] {name} (--from {skip_until})")
                continue

        domain = ds_cfg.get("domain", "unknown")
        print(f"\n{'='*60}\n  [{name}]  domain={domain}\n{'='*60}\n")

        # Stage 0: Download
        if not args.skip_download and not _is_done(progress, name, "stage0"):
            _mark(progress, name, "stage0", "running")
            with stage_logger("stage0"):
                run_stage0(only_dataset=name)
            _mark(progress, name, "stage0", "done")
        else:
            print(f"[SKIP] {name} — stage0 already done")

        # Phase 1 + 2 (v2)
        if not _is_done(progress, name, "v2"):
            _mark(progress, name, "v2", "running")
            with stage_logger("v2"):
                run_v2(only_dataset=name)
            _mark(progress, name, "v2", "done")
        else:
            print(f"[SKIP] {name} — v2 already done")

        run_daily_report()
        print(f"\n===== [{name}] COMPLETE =====\n")

    print("\n===== Pipeline v2 COMPLETE =====\n")


if __name__ == "__main__":
    main()
