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

REPO_ID = "mkd-chanwoo/keural-pretraining-dataset-raw"
CKPT_PATH = "checkpoint/download_checkpoint/download_checkpoint.json"
RAW_DIR = "data/raw"
META_DIR = "data/raw_meta"

def main():
    token = load_token()
    api = HfApi(token=token)

    with open(CKPT_PATH) as f:
        ckpt = json.load(f)

    done_datasets = [name for name, state in ckpt.items() if state.get("status") == "done"]

    print(f"\n업로드 대상: {done_datasets}\n")

    for name in done_datasets:
        safe_name = name.replace("/", "_")
        local_path = os.path.join(RAW_DIR, safe_name)

        if not os.path.exists(local_path):
            print(f"[SKIP] 폴더 없음: {local_path}")
            continue

        print(f"[UPLOAD] {name} → {REPO_ID}/{name}/")

        try:
            api.upload_folder(
                folder_path=local_path,
                repo_id=REPO_ID,
                repo_type="dataset",
                path_in_repo=name,
            )
            print(f"[DONE] {name}")

            # raw_meta status → uploaded
            meta_path = os.path.join(META_DIR, f"{safe_name}.json")
            if os.path.exists(meta_path):
                with open(meta_path, "r") as f:
                    meta = json.load(f)
                meta["status"] = "uploaded"
                with open(meta_path, "w") as f:
                    json.dump(meta, f, indent=2)

        except Exception as e:
            print(f"[ERROR] {name}: {e}")

    print("\n===== 업로드 완료 =====\n")

if __name__ == "__main__":
    main()
