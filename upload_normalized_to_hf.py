import os
import json
from huggingface_hub import HfApi

def load_token():
    with open(".env") as f:
        for line in f:
            if line.startswith("HF_TOKEN="):
                return line.strip().split("=", 1)[1]
    return None

REPO_ID             = "mkd-chanwoo/keural-normalized"
SAVEPOINT_PATH      = "checkpoint/savepoint/stage1_savepoint.json"
NORMALIZED_DIR      = "data/normalized"
NORMALIZED_META_DIR = "data/normalized_meta"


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

    return abs(sp_index - meta_total) / max(sp_index, meta_total) <= 0.001


def upload_dir(api, local_dir, repo_dir):
    if not os.path.exists(local_dir):
        print(f"[SKIP] 디렉토리 없음: {local_dir}")
        return

    files = [f for f in os.listdir(local_dir) if os.path.isfile(os.path.join(local_dir, f))]
    print(f"\n[{repo_dir}] {len(files)}개 파일 업로드 → {REPO_ID}/{repo_dir}")

    for fname in sorted(files):
        local_path = os.path.join(local_dir, fname)
        repo_path  = f"{repo_dir}/{fname}"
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

    upload_dir(api, NORMALIZED_DIR,      "normalized")
    upload_dir(api, NORMALIZED_META_DIR, "normalized_meta")

    print("\n===== 업로드 완료 =====")


if __name__ == "__main__":
    main()
