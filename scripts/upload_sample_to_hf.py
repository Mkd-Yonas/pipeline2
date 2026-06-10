"""
random_sampler.py로 뽑은 JSONL 샘플을 HuggingFace에 업로드

레포: mkd-chanwoo/keural-datasets-samples

Usage:
  python scripts/upload_sample_to_hf.py                          # scripts/sample/*.jsonl 전체
  python scripts/upload_sample_to_hf.py --file scripts/sample/random_sample_xxx.jsonl  # 특정 파일
"""

import argparse
import os
import sys
from glob import glob

from huggingface_hub import HfApi

REPO_ID = "mkd-chanwoo/keural-datasets-samples"


def load_token():
    if os.path.exists(".env"):
        with open(".env") as f:
            for line in f:
                if line.startswith("HF_TOKEN="):
                    return line.strip().split("=", 1)[1].strip()
    return os.environ.get("HF_TOKEN")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default=None, help="업로드할 특정 JSONL 파일 (기본: scripts/sample/*.jsonl 전체)")
    args = parser.parse_args()

    token = load_token()
    if not token:
        print("[ERROR] HF 토큰 없음 — .env에 HF_TOKEN= 추가 또는 HF_TOKEN 환경변수 설정", file=sys.stderr)
        sys.exit(1)

    if args.file:
        files = [args.file]
    else:
        files = sorted(glob("scripts/sample/*.jsonl"))

    if not files:
        print("[ERROR] 업로드할 파일 없음 — scripts/sample/*.jsonl 가 없습니다")
        sys.exit(1)

    api = HfApi(token=token)

    # 레포 없으면 생성
    try:
        api.create_repo(repo_id=REPO_ID, repo_type="dataset", exist_ok=True)
        print(f"[INFO] 레포 준비 완료: {REPO_ID}")
    except Exception as e:
        print(f"[ERROR] 레포 생성 실패: {e}", file=sys.stderr)
        sys.exit(1)

    for local_path in files:
        fname = os.path.basename(local_path)
        size_mb = os.path.getsize(local_path) / 1024 / 1024
        print(f"[업로드] {fname} ({size_mb:.1f}MB) ...")
        try:
            api.upload_file(
                path_or_fileobj=local_path,
                path_in_repo=f"data/{fname}",
                repo_id=REPO_ID,
                repo_type="dataset",
                commit_message=f"Add sample: {fname}",
            )
            print(f"  완료 → {REPO_ID}/data/{fname}")
        except Exception as e:
            print(f"  [SKIP] {e}")

    print(f"\n[완료] https://huggingface.co/datasets/{REPO_ID}")


if __name__ == "__main__":
    main()