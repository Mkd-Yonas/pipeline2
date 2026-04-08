"""
대용량 normalized JSONL 파일을 N등분하여 HuggingFace에 업로드

Usage:
  python scripts/bigsize_upload.py --peS2o
  python scripts/bigsize_upload.py --peS2o --parts 5
  python scripts/bigsize_upload.py --falcon-refinedweb --parts 3
  python scripts/bigsize_upload.py --starcoderdata --parts 3
"""

import os
import sys
import argparse

sys.path.insert(0, os.path.dirname(__file__))

from huggingface_hub import HfApi

REPO_ID        = "mkd-chanwoo/normalized-datasets-for-koreanLLM"
NORMALIZED_DIR = "data/normalized"


def load_token():
    with open(".env") as f:
        for line in f:
            if line.startswith("HF_TOKEN="):
                return line.strip().split("=", 1)[1]
    return None


def get_existing_files(api):
    try:
        return set(api.list_repo_files(repo_id=REPO_ID, repo_type="dataset"))
    except Exception:
        return set()


def count_lines(path):
    with open(path, "rb") as f:
        return sum(1 for _ in f)


def split_and_upload(api, dataset_name, num_parts, existing):
    fname = f"{dataset_name}.jsonl"
    local_path = os.path.join(NORMALIZED_DIR, fname)

    if not os.path.exists(local_path):
        print(f"[ERROR] 파일 없음: {local_path}")
        return

    parts = [f"{dataset_name}_part{i+1}.jsonl" for i in range(num_parts)]

    if all(p in existing for p in parts):
        print(f"[SKIP] {fname} (전체 파트 이미 업로드됨)")
        return

    print(f"[COUNT] {fname} 줄 수 세는 중...")
    total = count_lines(local_path)
    chunk = total // num_parts
    print(f"  총 {total:,}줄 → 각 ~{chunk:,}줄")

    # 파트별로 분할 → 업로드 → 삭제
    for idx, part_name in enumerate(parts):
        if part_name in existing:
            print(f"  [SKIP] {part_name} (이미 업로드됨)")
            continue

        tmp_path = f"/tmp/{part_name}"
        start = idx * chunk
        end   = start + chunk if idx < num_parts - 1 else total

        print(f"  [SPLIT] {part_name} (lines {start:,}~{end:,}) ...", flush=True)
        with open(local_path, "rb") as fin, open(tmp_path, "wb") as fout:
            for i, line in enumerate(fin):
                if i < start:
                    continue
                if i >= end:
                    break
                fout.write(line)

        print(f"  [UPLOAD] {part_name}", end=" ... ", flush=True)
        try:
            api.upload_file(
                path_or_fileobj=tmp_path,
                path_in_repo=part_name,
                repo_id=REPO_ID,
                repo_type="dataset",
            )
            print("done")
        except Exception as e:
            print(f"ERROR: {e}")
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    # 임시 파일 정리
    for t in tmp:
        if os.path.exists(t):
            os.remove(t)
    print(f"[DONE] {fname} 업로드 완료")


def main():
    parser = argparse.ArgumentParser(description="normalized JSONL N등분 업로드")
    parser.add_argument("--dataset", dest="dataset", help="데이터셋 이름 (예: peS2o)")
    parser.add_argument("--parts", type=int, default=3, help="분할 수 (기본값: 3)")

    args, unknown = parser.parse_known_args()

    dataset_name = args.dataset
    if dataset_name is None:
        for arg in unknown:
            if arg.startswith("--") and arg != "--parts":
                dataset_name = arg[2:].replace(".jsonl", "")
                break

    if dataset_name is None:
        print("Usage: python scripts/bigsize_upload.py --<dataset_name> [--parts N]")
        sys.exit(1)

    print(f"\n===== bigsize_upload: {dataset_name} ({args.parts}등분) =====\n")

    token = load_token()
    api   = HfApi(token=token)

    print("[INFO] 기존 업로드 파일 확인 중...")
    existing = get_existing_files(api)

    split_and_upload(api, dataset_name, args.parts, existing)

    print("\n===== 완료 =====")


if __name__ == "__main__":
    main()
