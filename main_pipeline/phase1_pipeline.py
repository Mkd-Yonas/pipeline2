"""
Phase 1 Pipeline — Raw → Normalize → MinHash → Bucket

모든 데이터셋에 대해 순서대로:
  raw 파일 읽기 → normalize → MinHash → bucket_{N}.jsonl 저장

출력: data/v2/buckets/{dataset}/bucket_N.jsonl
체크포인트: checkpoint/v2/phase1/{dataset}.json

Usage (단독 실행):
  python main_pipeline/phase1_pipeline.py
  python main_pipeline/phase1_pipeline.py --dataset fineweb
"""

import argparse
import json
import os
import yaml
from datetime import datetime, timezone, timedelta

from module.v2.phase1 import run_phase1

KST = timezone(timedelta(hours=9))

PROGRESS_PATH = "checkpoint/v2/pipeline_progress.json"


def _load_cfg():
    with open("config/pipeline_config.yaml") as f:
        raw = yaml.safe_load(f)
    v2 = raw.get("v2", {})
    return {
        "num_buckets":      v2.get("num_buckets",       32),
        "minhash_num_perm": v2.get("minhash_num_perm",  128),
        "phase1": {
            "num_workers": v2.get("num_workers_phase1", 4),
        },
        "tokenizer_path": raw.get("tokenizer_path", "tokenizer/keural_tokenizer.model"),
        "fasttext_model": "lid.176.bin",
    }


def _load_datasets():
    with open("config/datasets.yaml") as f:
        return yaml.safe_load(f).get("datasets", {})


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


def run(only_dataset=None):
    print("\n===== Phase 1 Pipeline START =====\n")

    cfg      = _load_cfg()
    datasets = _load_datasets()
    progress = _load_progress()

    os.makedirs("data/v2/buckets", exist_ok=True)

    print(f"[CONFIG] num_buckets={cfg['num_buckets']} "
          f"minhash_perm={cfg['minhash_num_perm']} "
          f"workers={cfg['phase1']['num_workers']}")

    for name, ds_cfg in datasets.items():
        if only_dataset and name != only_dataset:
            continue

        domain    = ds_cfg.get("domain", "unknown")
        safe_name = name.replace("/", "_")
        raw_dir   = os.path.join("data/stage0/raw", safe_name)

        if not os.path.exists(raw_dir):
            print(f"[SKIP] {name} — raw_dir not found: {raw_dir}")
            continue

        ds_state = progress.get(name, {})

        if ds_state.get("phase1_done"):
            print(f"[SKIP] {name} — Phase 1 already done")
            continue

        print(f"\n[Phase1] {name}  (domain={domain})")

        dataset_cfg = dict(cfg)
        dataset_cfg["text_field"] = ds_cfg.get("text_field")

        ds_state["phase1_status"] = "running"
        progress[name] = ds_state
        _save_progress(progress)

        run_phase1(safe_name, domain, raw_dir, dataset_cfg)

        ds_state["phase1_done"]   = True
        ds_state["phase1_status"] = "done"
        progress[name] = ds_state
        _save_progress(progress)

        print(f"[Phase1] {name} — complete")

    print("\n===== Phase 1 Pipeline COMPLETE =====\n")
    print("  → 다음 단계: python main_pipeline/phase2_pipeline.py")


def main():
    parser = argparse.ArgumentParser(description="Phase 1 Pipeline")
    parser.add_argument("--dataset", default=None, help="특정 데이터셋만 실행")
    args = parser.parse_args()
    run(only_dataset=args.dataset)


if __name__ == "__main__":
    main()
