"""
peS2o_part2.jsonl (599GB) → part2a + part2b 로 분할 후 허깅페이스 업로드
"""

import os
from huggingface_hub import HfApi

REPO_ID   = "mkd-chanwoo/keural-normalized"
SRC       = "/tmp/peS2o_part2.jsonl"
PART2A    = "/tmp/peS2o_part2a.jsonl"
PART2B    = "/tmp/peS2o_part2b.jsonl"


def load_token():
    with open(".env") as f:
        for line in f:
            if line.startswith("HF_TOKEN="):
                return line.strip().split("=", 1)[1]
    return None


def split_with_progress():
    print(f"[SPLIT] 라인 수 계산 중...")
    with open(SRC, "rb") as f:
        total = sum(1 for _ in f)
    mid = total // 2
    print(f"[SPLIT] 총 {total:,}줄 → 절반={mid:,}줄")

    from tqdm import tqdm
    with open(SRC, "rb") as fin, \
         open(PART2A, "wb") as fa, \
         open(PART2B, "wb") as fb:
        for i, line in enumerate(tqdm(fin, total=total, desc="splitting", unit="lines")):
            if i < mid:
                fa.write(line)
            else:
                fb.write(line)

    size_a = os.path.getsize(PART2A) / 1024**3
    size_b = os.path.getsize(PART2B) / 1024**3
    print(f"[SPLIT] 완료 | part2a={size_a:.1f}GB  part2b={size_b:.1f}GB")


def upload_with_progress(api, local_path, repo_name):
    size_gb = os.path.getsize(local_path) / 1024**3
    print(f"\n[UPLOAD] {repo_name}  ({size_gb:.1f}GB)")

    from tqdm import tqdm
    from tqdm.utils import CallbackIOWrapper

    with open(local_path, "rb") as f:
        total_bytes = os.path.getsize(local_path)
        with tqdm(total=total_bytes, unit="B", unit_scale=True, desc=repo_name) as pbar:
            wrapped = CallbackIOWrapper(pbar.update, f, "read")
            api.upload_file(
                path_or_fileobj=wrapped,
                path_in_repo=repo_name,
                repo_id=REPO_ID,
                repo_type="dataset",
            )
    print(f"[DONE] {repo_name}")


def main():
    token = load_token()
    api   = HfApi(token=token)

    # 이미 업로드된 파일 확인
    existing = set(api.list_repo_files(repo_id=REPO_ID, repo_type="dataset"))
    part2a_done = "peS2o_part2a.jsonl" in existing
    part2b_done = "peS2o_part2b.jsonl" in existing

    if part2a_done and part2b_done:
        print("[SKIP] part2a, part2b 이미 업로드됨")
        return

    # 분할
    if not os.path.exists(PART2A) or not os.path.exists(PART2B):
        split_with_progress()
    else:
        size_a = os.path.getsize(PART2A) / 1024**3
        size_b = os.path.getsize(PART2B) / 1024**3
        print(f"[SKIP] 분할 파일 이미 존재 | part2a={size_a:.1f}GB  part2b={size_b:.1f}GB")

    # 업로드
    if not part2a_done:
        upload_with_progress(api, PART2A, "peS2o_part2a.jsonl")
    else:
        print("[SKIP] peS2o_part2a.jsonl 이미 업로드됨")

    if not part2b_done:
        upload_with_progress(api, PART2B, "peS2o_part2b.jsonl")
    else:
        print("[SKIP] peS2o_part2b.jsonl 이미 업로드됨")

    print("\n===== 완료 =====")


if __name__ == "__main__":
    main()
