"""
Phase 2 Pipeline — Bucket → Filter → Dedup → Shard

Phase 1 완료 후 실행. 데이터셋별로 순서대로:
  bucket_N.jsonl 읽기 → Quality/Lang/Toxic Filter → Exact/Near Dedup → Token → domain별 shard 저장

입력: data/v2/buckets/{dataset}/bucket_N.jsonl
출력: data/v2/shards/{domain}/
체크포인트: checkpoint/v2/phase2/{dataset}_bucket_N.ckpt

Usage (단독 실행):
  python main_pipeline/phase2_pipeline.py
  python main_pipeline/phase2_pipeline.py --dataset fineweb
"""

import argparse
import json
import os
import yaml
from datetime import datetime, timezone, timedelta

from module.v2.phase2 import run_phase2

KST = timezone(timedelta(hours=9))

PROGRESS_PATH = "checkpoint/v2/pipeline_progress.json"
REPORT_DIR    = "evidence/reports/v2"


def _load_cfg():
    with open("config/pipeline_config.yaml") as f:
        raw = yaml.safe_load(f)
    v2 = raw.get("v2", {})
    return {
        "num_buckets":      v2.get("num_buckets",       32),
        "minhash_num_perm": v2.get("minhash_num_perm",  128),
        "phase2": {
            "num_workers":    v2.get("num_workers_phase2", 8),
            "max_restarts":   v2.get("max_restarts",       3),
            "check_interval": v2.get("check_interval",     10),
        },
        "filters": {
            "quality": {
                "min_chars": raw.get("quality_filter", {}).get("min_chars", 200),
                "max_chars": raw.get("quality_filter", {}).get("max_chars", 1_000_000),
            },
            "language": {
                "confidence_threshold": raw.get("language_filter", {})
                                            .get("confidence_threshold", 0.75),
            },
            "toxicity": {
                "exempt_domains": raw.get("toxicity_filter", {})
                                      .get("exempt_domains", ["code"]),
            },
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


def _save_report(safe_name, result):
    os.makedirs(REPORT_DIR, exist_ok=True)
    path = os.path.join(REPORT_DIR, f"{safe_name}.json")
    with open(path, "w") as f:
        json.dump({
            "dataset":   safe_name,
            "timestamp": datetime.now(KST).isoformat(),
            **result,
        }, f, indent=2, ensure_ascii=False)


def run(only_dataset=None):
    print("\n===== Phase 2 Pipeline START =====\n")

    cfg      = _load_cfg()
    datasets = _load_datasets()
    progress = _load_progress()

    os.makedirs("data/v2/shards", exist_ok=True)

    print(f"[CONFIG] phase2_workers={cfg['phase2']['num_workers']} "
          f"max_restarts={cfg['phase2']['max_restarts']}")

    for name, ds_cfg in datasets.items():
        if only_dataset and name != only_dataset:
            continue

        safe_name = name.replace("/", "_")
        ds_state  = progress.get(name, {})

        # Phase 1 완료 확인
        if not ds_state.get("phase1_done"):
            print(f"[SKIP] {name} — Phase 1 not done yet")
            continue

        if ds_state.get("phase2_done"):
            print(f"[SKIP] {name} — Phase 2 already done")
            continue

        print(f"\n[Phase2] {name}")

        dataset_cfg = dict(cfg)
        dataset_cfg["text_field"] = ds_cfg.get("text_field") 

        ds_state["phase2_status"] = "running"
        progress[name] = ds_state
        _save_progress(progress)

        result = run_phase2(safe_name, dataset_cfg)
        _save_report(safe_name, result)

        ds_state["phase2_done"]   = True
        ds_state["phase2_status"] = "done"
        ds_state["done"]          = True
        progress[name] = ds_state
        _save_progress(progress)

        final = result.get("stats", {}).get("final", 0)
        print(f"[Phase2] {name} — complete. final={final:,}")

    print("\n===== Phase 2 Pipeline COMPLETE =====\n")


def main():
    parser = argparse.ArgumentParser(description="Phase 2 Pipeline")
    parser.add_argument("--dataset", default=None, help="특정 데이터셋만 실행")
    args = parser.parse_args()
    run(only_dataset=args.dataset)


if __name__ == "__main__":
    main()
