"""
대용량 normalized JSONL 파일을 N등분하여 HuggingFace에 업로드
45GB 초과 파트는 자동으로 sub-분할 (HF 50GB 제한 대응)
sub 파트는 tmp 파일로 하나씩 write → upload → delete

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
MAX_PART_BYTES = 150 * 1024 ** 3  # 150GB — 이 초과 시 sub 분할 (tmp 파일 업로드는 제한 없음)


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


def upload_tmp(api, local_path, repo_name, byte_start, byte_end):
    """원본에서 byte_start~byte_end 구간을 tmp 파일로 쓰고 업로드 후 삭제"""
    tmp_path = f"/tmp/{repo_name}"
    size = byte_end - byte_start
    print(f"  [SPLIT] {repo_name} ({size/1024**3:.1f}GB) ...", flush=True)
    CHUNK = 64 * 1024 * 1024  # 64MB
    with open(local_path, "rb") as fin, open(tmp_path, "wb") as fout:
        fin.seek(byte_start)
        remaining = size
        while remaining > 0:
            data = fin.read(min(CHUNK, remaining))
            if not data:
                break
            fout.write(data)
            remaining -= len(data)

    actual_size = os.path.getsize(tmp_path)
    print(f"  [UPLOAD] {repo_name} ({actual_size/1024**3:.1f}GB)", end=" ... ", flush=True)
    try:
        api.upload_file(
            path_or_fileobj=tmp_path,
            path_in_repo=repo_name,
            repo_id=REPO_ID,
            repo_type="dataset",
        )
        print("done")
    except Exception as e:
        print(f"ERROR: {e}")
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def calc_byte_splits(local_path, line_start, line_end, num_sub, total_bytes):
    """라인 범위를 바이트 기준으로 균등하게 num_sub 분할, 줄 경계 맞춤"""
    target = total_bytes / num_sub
    splits = []  # (byte_start, byte_end)
    accumulated = 0
    seg_byte_start = None

    with open(local_path, "rb") as f:
        # line_start까지 seek
        for _ in range(line_start):
            f.readline()
        seg_byte_start = f.tell()

        for i in range(line_start, line_end):
            line = f.readline()
            accumulated += len(line)
            if accumulated >= target * (len(splits) + 1) and len(splits) < num_sub - 1:
                splits.append((seg_byte_start, f.tell()))
                seg_byte_start = f.tell()

        splits.append((seg_byte_start, f.tell()))

    return splits


def split_and_upload(api, dataset_name, num_parts, existing):
    fname = f"{dataset_name}.jsonl"
    local_path = os.path.join(NORMALIZED_DIR, fname)

    if not os.path.exists(local_path):
        print(f"[ERROR] 파일 없음: {local_path}")
        return

    file_size = os.path.getsize(local_path)
    print(f"[COUNT] {fname} 줄 수 세는 중... ({file_size/1024**3:.1f}GB)")
    total = count_lines(local_path)
    chunk = total // num_parts
    bytes_per_line = file_size / total if total > 0 else 0
    print(f"  총 {total:,}줄 → 각 ~{chunk:,}줄 (~{chunk*bytes_per_line/1024**3:.1f}GB)")

    for idx in range(num_parts):
        start = idx * chunk
        end   = start + chunk if idx < num_parts - 1 else total
        base  = f"{dataset_name}_part{idx+1}"
        est_size = (end - start) * bytes_per_line

        part_name = f"{base}.jsonl"

        # 이미 통파일로 올라간 경우 SKIP
        if part_name in existing:
            print(f"  [SKIP] {part_name} (이미 업로드됨)")
            continue

        # sub 분할 파일이 이미 올라간 경우 SKIP (part5_a, part5_b, ...)
        sub_already = [k for k in existing if k.startswith(f"{base}_") and k.endswith(".jsonl")]
        if sub_already:
            print(f"  [SKIP] {base} (sub 파트 이미 업로드됨: {sorted(sub_already)})")
            continue

        # 정확한 바이트 스캔 (읽기만, 디스크 사용 없음)
        print(f"  [SCAN] {part_name} (lines {start:,}~{end:,}) ...", flush=True)
        actual_bytes = 0
        with open(local_path, "rb") as fin:
            for i, line in enumerate(fin):
                if i < start:
                    continue
                if i >= end:
                    break
                actual_bytes += len(line)
        print(f"  → {actual_bytes/1024**3:.1f}GB", flush=True)

        if actual_bytes > MAX_PART_BYTES:
            num_sub = 5
            print(f"  [OVERSIZED] {part_name} {actual_bytes/1024**3:.1f}GB → {num_sub}등분 (바이트 기준, ~{actual_bytes/num_sub/1024**3:.1f}GB씩)", flush=True)
            byte_splits = calc_byte_splits(local_path, start, end, num_sub, actual_bytes)

            for s, (b_start, b_end) in enumerate(byte_splits):
                sub_name = f"{base}_{chr(ord('a') + s)}.jsonl"

                if sub_name in existing:
                    print(f"  [SKIP] {sub_name} (이미 업로드됨)")
                    continue

                upload_tmp(api, local_path, sub_name, b_start, b_end)
        else:
            # 바이트 기준 경계 계산
            byte_splits = calc_byte_splits(local_path, start, end, 1, actual_bytes)
            b_start, b_end = byte_splits[0]
            upload_tmp(api, local_path, part_name, b_start, b_end)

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
