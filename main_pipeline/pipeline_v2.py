"""
Pipeline v2 오케스트레이터

데이터셋별 순차:
  Stage 0   : 다운로드 (run_pipeline.py에서 처리)
  Phase 1   : Raw → Normalize → Bucket  (phase1_pipeline.py)
  Phase 2   : Bucket → Filter → Shard   (phase2_pipeline.py)

단독 실행 시 Phase 1 → Phase 2 순서 보장.
run_pipeline.py에서 호출 시도 동일.

Usage:
  python main_pipeline/pipeline_v2.py
  python main_pipeline/pipeline_v2.py --dataset fineweb
"""

import argparse

from main_pipeline.phase1_pipeline import run as run_phase1_all
from main_pipeline.phase2_pipeline import run as run_phase2_all


def run(only_dataset=None):
    print("\n===== Pipeline v2 START =====\n")
    run_phase1_all(only_dataset=only_dataset)
    run_phase2_all(only_dataset=only_dataset)
    print("\n===== Pipeline v2 COMPLETE =====\n")


def main():
    parser = argparse.ArgumentParser(description="Pipeline v2")
    parser.add_argument("--dataset", default=None)
    args = parser.parse_args()
    run(only_dataset=args.dataset)


if __name__ == "__main__":
    main()
