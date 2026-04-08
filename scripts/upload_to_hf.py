"""
HuggingFace 업로드 통합 스크립트

Usage:
  python scripts/upload_to_hf.py --stage0        # raw data
  python scripts/upload_to_hf.py --normalized    # normalized data
  python scripts/upload_to_hf.py --stage1        # middle data (stage1 출력)
  python scripts/upload_to_hf.py --stage2        # stage2 shards + reports
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))


def main():
    parser = argparse.ArgumentParser(description="HuggingFace 업로드")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--stage0", action="store_true", help="raw data 업로드")
    group.add_argument("--normalized", action="store_true", help="normalized data 업로드")
    group.add_argument("--stage1", action="store_true", help="middle data (stage1 출력) 업로드")
    group.add_argument("--stage2", action="store_true", help="stage2 shards + reports 업로드")
    args = parser.parse_args()

    if args.stage0:
        import upload_raw_to_hf as m
    elif args.normalized:
        import upload_normalized_to_hf as m
    elif args.stage1:
        import upload_middle_to_hf as m
    elif args.stage2:
        import upload_shards_to_hf2 as m

    m.main()


if __name__ == "__main__":
    main()