import os
import json
from huggingface_hub import HfApi

def load_token():
    with open(".env") as f:
        for line in f:
            if line.startswith("HF_TOKEN="):
                return line.strip().split("=", 1)[1]
    return None

REPO_ID             = "mkd-chanwoo/normalized-datasets-for-koreanLLM"
SAVEPOINT_PATH      = "checkpoint/savepoint/stage1_savepoint.json"
NORMALIZED_DIR      = "data/normalized"
NORMALIZED_META_DIR = "data/normalized_meta"
SKIP_FILES          = set()
SIZE_LIMIT_BYTES    = 490 * 1024 ** 3  # 490GB
BIGSIZE_THRESHOLD   = 100 * 1024 ** 3  # 100GB


def is_complete(name, savepoint):
    meta_path = os.path.join(NORMALIZED_META_DIR, f"{name}.jsonl")
    if not os.path.exists(meta_path):
        return False
    if name not in savepoint:
        return False

    sp_index = savepoint[name]["index"]

    with open(meta_path) as f:
        lines = [l for l in f.readlines() if l.strip()]
    if not lines:
        return False

    last = json.loads(lines[-1])
    if last["stats"]["total_seen"] == 1 and len(lines) >= 2:
        last = json.loads(lines[-2])
    meta_total = last["stats"]["total_seen"]

    if max(sp_index, meta_total) == 0:
        return False
    return abs(sp_index - meta_total) / max(sp_index, meta_total) <= 0.001


def get_existing_files(api):
    try:
        return set(api.list_repo_files(repo_id=REPO_ID, repo_type="dataset"))
    except Exception:
        return set()


def count_lines(path):
    with open(path, "rb") as f:
        return sum(1 for _ in f)


def split_and_upload(api, local_path, fname, existing):
    """500GB 초과 파일을 절반으로 쪼개서 업로드"""
    base = fname.replace(".jsonl", "")
    part1_name = f"{base}_part1.jsonl"
    part2_name = f"{base}_part2.jsonl"

    part1_done = part1_name in existing
    part2_done = part2_name in existing

    if part1_done and part2_done:
        print(f"  [SKIP] {fname} (part1, part2 이미 업로드됨)")
        return

    print(f"  [SPLIT] {fname} → {part1_name}, {part2_name}")
    total = count_lines(local_path)
    mid = total // 2

    tmp1 = f"/tmp/{part1_name}"
    tmp2 = f"/tmp/{part2_name}"

    if not part1_done or not part2_done:
        print(f"  [SPLIT] 총 {total:,}줄, 절반={mid:,}줄 분할 중...")
        with open(local_path, "rb") as fin, \
             open(tmp1, "wb") as f1, \
             open(tmp2, "wb") as f2:
            for i, line in enumerate(fin):
                if i < mid:
                    f1.write(line)
                else:
                    f2.write(line)
        print(f"  [SPLIT] 분할 완료")

    for part_name, tmp_path in [(part1_name, tmp1), (part2_name, tmp2)]:
        if part_name in existing:
            print(f"  [SKIP] {part_name} (이미 업로드됨)")
            continue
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

    # 임시 파일 정리
    for tmp in [tmp1, tmp2]:
        if os.path.exists(tmp):
            os.remove(tmp)


def upload_normalized(api, existing):
    if not os.path.exists(NORMALIZED_DIR):
        print(f"[SKIP] 디렉토리 없음: {NORMALIZED_DIR}")
        return

    files = [f for f in os.listdir(NORMALIZED_DIR) if os.path.isfile(os.path.join(NORMALIZED_DIR, f))]
    print(f"\n[normalized] {len(files)}개 파일 확인")

    for fname in sorted(files):
        if fname in SKIP_FILES:
            print(f"  [SKIP] {fname} (임시 스킵)")
            continue

        local_path = os.path.join(NORMALIZED_DIR, fname)
        size = os.path.getsize(local_path)

        if size > BIGSIZE_THRESHOLD:
            print(f"  [SKIP] {fname} ({size / 1024**3:.1f}GB) — bigsize_upload.py 로 수동 업로드 필요")
            continue

        if size > SIZE_LIMIT_BYTES:
            split_and_upload(api, local_path, fname, existing)
            continue

        if fname in existing:
            print(f"  [SKIP] {fname} (이미 업로드됨)")
            continue

        print(f"  [UPLOAD] {fname}", end=" ... ", flush=True)
        try:
            api.upload_file(
                path_or_fileobj=local_path,
                path_in_repo=fname,
                repo_id=REPO_ID,
                repo_type="dataset",
            )
            print("done")
        except Exception as e:
            print(f"ERROR: {e}")


def upload_meta(api, existing):
    if not os.path.exists(NORMALIZED_META_DIR):
        print(f"[SKIP] 디렉토리 없음: {NORMALIZED_META_DIR}")
        return

    files = [f for f in os.listdir(NORMALIZED_META_DIR) if os.path.isfile(os.path.join(NORMALIZED_META_DIR, f))]
    print(f"\n[normalized_meta] {len(files)}개 파일 확인")

    for fname in sorted(files):
        repo_path = f"normalized_meta/{fname}"
        if repo_path in existing:
            print(f"  [SKIP] {fname} (이미 업로드됨)")
            continue
        local_path = os.path.join(NORMALIZED_META_DIR, fname)
        print(f"  [UPLOAD] {fname}", end=" ... ", flush=True)
        try:
            api.upload_file(
                path_or_fileobj=local_path,
                path_in_repo=repo_path,
                repo_id=REPO_ID,
                repo_type="dataset",
            )
            print("done")
        except Exception as e:
            print(f"ERROR: {e}")


def main():
    token = load_token()
    api   = HfApi(token=token)

    with open(SAVEPOINT_PATH) as f:
        savepoint = json.load(f)

    complete   = [n for n in savepoint if is_complete(n, savepoint)]
    incomplete = [n for n in savepoint if not is_complete(n, savepoint)]

    print(f"\n완료된 데이터셋  : {complete}")
    print(f"미완료 데이터셋 : {incomplete}")

    existing = get_existing_files(api)
    upload_normalized(api, existing)
    upload_meta(api, existing)

    print("\n===== 업로드 완료 =====")


if __name__ == "__main__":
    main()
