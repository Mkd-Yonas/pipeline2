"""
peS2o 원본에서 후반부(part2)를 part2a + part2b로 쪼개서 순차 업로드.
업로드 완료 즉시 임시파일 삭제 → 최대 ~300GB만 추가 사용.

원본 총 라인: 151,960,046
part1: 0 ~ 75,980,022  (이미 업로드됨)
part2: 75,980,023 ~ 끝  → part2a / part2b 로 분할
"""

import os
from tqdm import tqdm
from tqdm.utils import CallbackIOWrapper
from huggingface_hub import HfApi

REPO_ID  = "mkd-chanwoo/keural-normalized"
SRC      = "data/normalized/peS2o.jsonl"
PART2A   = "/tmp/peS2o_part2a.jsonl"
PART2B   = "/tmp/peS2o_part2b.jsonl"

TOTAL_LINES  = 151_960_046
PART1_LINES  = TOTAL_LINES // 2
PART2_START  = PART1_LINES
PART2_LINES  = TOTAL_LINES - PART1_LINES
PART2A_LINES = PART2_LINES // 2


def load_token():
    with open(".env") as f:
        for line in f:
            if line.startswith("HF_TOKEN="):
                return line.strip().split("=", 1)[1]
    return None


def upload_file(api, local_path, repo_name):
    size_gb = os.path.getsize(local_path) / 1024**3
    print(f"\n[UPLOAD] {repo_name}  ({size_gb:.1f}GB) ...")
    api.upload_file(
        path_or_fileobj=local_path,
        path_in_repo=repo_name,
        repo_id=REPO_ID,
        repo_type="dataset",
    )
    print(f"[DONE] {repo_name}")


def main():
    token = load_token()
    api   = HfApi(token=token)

    existing    = set(api.list_repo_files(repo_id=REPO_ID, repo_type="dataset"))
    part2a_done = "peS2o_part2a.jsonl" in existing
    part2b_done = "peS2o_part2b.jsonl" in existing

    if part2a_done and part2b_done:
        print("[SKIP] part2a, part2b 이미 업로드됨")
        return

    print(f"[INFO] 원본: {SRC}")
    print(f"[INFO] part2 시작={PART2_START:,}  part2a 라인={PART2A_LINES:,}")

    # ── part2a ──────────────────────────────────────────────────
    if not part2a_done:
        if not os.path.exists(PART2A):
            print(f"\n[SPLIT] part2a 생성 중 ({PART2A_LINES:,}줄)...")
            with open(SRC, "rb") as fin, open(PART2A, "wb") as fa:
                for i, line in enumerate(tqdm(fin, total=TOTAL_LINES, desc="part2a", unit="lines")):
                    if i < PART2_START:
                        continue
                    if i >= PART2_START + PART2A_LINES:
                        break
                    fa.write(line)
            print(f"[SPLIT] part2a 완료: {os.path.getsize(PART2A)/1024**3:.1f}GB")
        else:
            print(f"[SKIP] part2a 이미 존재: {os.path.getsize(PART2A)/1024**3:.1f}GB")

        upload_file(api, PART2A, "peS2o_part2a.jsonl")
        os.remove(PART2A)
        print(f"[DELETE] {PART2A}")
    else:
        print("[SKIP] peS2o_part2a.jsonl 이미 업로드됨")

    # ── part2b ──────────────────────────────────────────────────
    if not part2b_done:
        part2b_start = PART2_START + PART2A_LINES
        if not os.path.exists(PART2B):
            print(f"\n[SPLIT] part2b 생성 중...")
            with open(SRC, "rb") as fin, open(PART2B, "wb") as fb:
                for i, line in enumerate(tqdm(fin, total=TOTAL_LINES, desc="part2b", unit="lines")):
                    if i < part2b_start:
                        continue
                    fb.write(line)
            print(f"[SPLIT] part2b 완료: {os.path.getsize(PART2B)/1024**3:.1f}GB")
        else:
            print(f"[SKIP] part2b 이미 존재: {os.path.getsize(PART2B)/1024**3:.1f}GB")

        upload_file(api, PART2B, "peS2o_part2b.jsonl")
        os.remove(PART2B)
        print(f"[DELETE] {PART2B}")
    else:
        print("[SKIP] peS2o_part2b.jsonl 이미 업로드됨")

    print("\n===== 완료 =====")


if __name__ == "__main__":
    main()
