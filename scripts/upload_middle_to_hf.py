import os
import json
from huggingface_hub import HfApi

def load_token():
    with open(".env") as f:
        for line in f:
            if line.startswith("HF_TOKEN="):
                return line.strip().split("=", 1)[1]
    return None

REPO_ID       = "mkd-chanwoo/filtered-datasets-for-koreanLLM"
MIDDLE_DIR    = "data/middle"
META_DIR      = "data/metadata"
SAVEPOINT_PATH = "checkpoint/savepoint/stage1_savepoint.json"


def get_existing_folders(api):
    """이미 허깅페이스에 올라간 경로 목록."""
    try:
        files = api.list_repo_files(repo_id=REPO_ID, repo_type="dataset")
        # "domain/dataset/worker_0.jsonl" → "domain/dataset" 추출
        folders = set()
        for f in files:
            parts = f.split("/")
            if len(parts) >= 2:
                folders.add("/".join(parts[:2]))
        return folders
    except Exception:
        return set()


def main():
    token = load_token()
    api   = HfApi(token=token)

    # savepoint에서 완료/미완료 출력
    with open(SAVEPOINT_PATH) as f:
        sp = json.load(f)

    complete   = [n for n, s in sp.items() if s.get("status") == "done"]
    incomplete = [n for n, s in sp.items() if s.get("status") != "done"]
    print(f"\n완료된 데이터셋  : {complete}")
    print(f"미완료 데이터셋 : {incomplete}\n")

    # 이미 올라간 폴더 확인
    print("[INFO] 허깅페이스 기존 업로드 확인 중...")
    existing = get_existing_folders(api)
    if existing:
        print(f"[INFO] 이미 업로드된 폴더: {existing}\n")

    # middle 데이터 업로드 (domain/dataset 단위)
    for domain in sorted(os.listdir(MIDDLE_DIR)):
        domain_path = os.path.join(MIDDLE_DIR, domain)
        if not os.path.isdir(domain_path):
            continue

        for dataset in sorted(os.listdir(domain_path)):
            dataset_path = os.path.join(domain_path, dataset)
            if not os.path.isdir(dataset_path):
                continue

            repo_path = f"{domain}/{dataset}"

            if repo_path in existing:
                print(f"[SKIP] {repo_path} (이미 업로드됨)")
                continue

            print(f"[UPLOAD] {repo_path} → {REPO_ID}/{repo_path}", flush=True)
            try:
                api.upload_folder(
                    folder_path=dataset_path,
                    repo_id=REPO_ID,
                    repo_type="dataset",
                    path_in_repo=repo_path,
                )
                print(f"[DONE] {repo_path}")
            except Exception as e:
                print(f"[ERROR] {repo_path}: {e}")

    # metadata 업로드
    if os.path.exists(META_DIR):
        for sub in sorted(os.listdir(META_DIR)):
            sub_path = os.path.join(META_DIR, sub)
            if not os.path.isdir(sub_path):
                continue

            repo_path = f"metadata/{sub}"
            if repo_path in existing:
                print(f"[SKIP] {repo_path} (이미 업로드됨)")
                continue

            print(f"[UPLOAD] {repo_path} → {REPO_ID}/{repo_path}", flush=True)
            try:
                api.upload_folder(
                    folder_path=sub_path,
                    repo_id=REPO_ID,
                    repo_type="dataset",
                    path_in_repo=repo_path,
                )
                print(f"[DONE] {repo_path}")
            except Exception as e:
                print(f"[ERROR] {repo_path}: {e}")

    print("\n===== 업로드 완료 =====")


if __name__ == "__main__":
    main()
