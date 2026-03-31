import os
import json
from huggingface_hub import HfApi

# .env에서 토큰 로드
def load_token():
    with open(".env") as f:
        for line in f:
            if line.startswith("HF_TOKEN="):
                return line.strip().split("=", 1)[1]
    return None

REPO_ID = "mkd-chanwoo/keural-normalized"
SAVEPOINT_PATH = "checkpoint/savepoint/stage1_savepoint.json"
NORMALIZED_DIR = "data/normalized"
NORMALIZED_META_DIR = "data/normalized_meta"

def is_complete(name):
    """savepoint index와 normalized_meta 마지막 total_seen 비교해서 완료 여부 판단"""
    meta_path = os.path.join(NORMALIZED_META_DIR, f"{name}.jsonl")
    if not os.path.exists(meta_path):
        return False

    with open(SAVEPOINT_PATH) as f:
        savepoint = json.load(f)

    if name not in savepoint:
        return False

    sp_index = savepoint[name]["index"]

    with open(meta_path) as f:
        lines = [l for l in f.readlines() if l.strip()]

    if not lines:
        return False

    # 마지막 줄 total_seen이 1이면 재시작된 것 → 끝에서 2번째 확인
    last = json.loads(lines[-1])
    if last["stats"]["total_seen"] == 1 and len(lines) >= 2:
        last = json.loads(lines[-2])

    meta_total = last["stats"]["total_seen"]

    # index와 meta total_seen이 거의 일치하면 완료 (오차 0.1% 이내)
    return abs(sp_index - meta_total) / max(sp_index, meta_total) <= 0.001

def main():
    token = load_token()
    api = HfApi(token=token)

    with open(SAVEPOINT_PATH) as f:
        savepoint = json.load(f)

    complete = [name for name in savepoint if is_complete(name)]
    incomplete = [name for name in savepoint if not is_complete(name)]

    print(f"\n완료된 데이터셋: {complete}")
    print(f"미완료 (스킵): {incomplete}\n")

    for name in complete:
        jsonl_path = os.path.join(NORMALIZED_DIR, f"{name}.jsonl")

        if not os.path.exists(jsonl_path):
            print(f"[SKIP] 파일 없음: {jsonl_path}")
            continue

        print(f"[UPLOAD] {name}.jsonl → {REPO_ID}")

        try:
            api.upload_file(
                path_or_fileobj=jsonl_path,
                path_in_repo=f"{name}.jsonl",
                repo_id=REPO_ID,
                repo_type="dataset",
            )
            print(f"[DONE] {name}.jsonl")

        except Exception as e:
            print(f"[ERROR] {name}: {e}")

    print("\n===== 업로드 완료 =====\n")

if __name__ == "__main__":
    main()
