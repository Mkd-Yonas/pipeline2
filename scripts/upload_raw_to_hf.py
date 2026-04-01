import os
import json
from huggingface_hub import HfApi

def load_token():
    with open(".env") as f:
        for line in f:
            if line.startswith("HF_TOKEN="):
                return line.strip().split("=", 1)[1]
    return None

REPO_ID   = "mkd-chanwoo/keural-pretraining-dataset-raw"
CKPT_PATH = "checkpoint/download_checkpoint/download_checkpoint.json"
RAW_DIR   = "data/raw"
META_DIR  = "data/raw_meta"


def main():
    token = load_token()
    api   = HfApi(token=token)

    with open(CKPT_PATH) as f:
        ckpt = json.load(f)

    complete   = [n for n, s in ckpt.items() if s.get("status") == "done"]
    incomplete = [n for n, s in ckpt.items() if s.get("status") != "done"]

    print(f"\n완료된 데이터셋  : {complete}")
    print(f"미완료 데이터셋 : {incomplete}")

    for name, state in ckpt.items():
        safe_name  = name.replace("/", "_")
        local_path = os.path.join(RAW_DIR, safe_name)

        if not os.path.exists(local_path):
            print(f"\n[SKIP] 폴더 없음: {local_path}")
            continue

        print(f"\n[UPLOAD] {name} → {REPO_ID}/{name}/", end=" ... ", flush=True)
        try:
            api.upload_folder(
                folder_path=local_path,
                repo_id=REPO_ID,
                repo_type="dataset",
                path_in_repo=name,
            )
            print("done")

            meta_path = os.path.join(META_DIR, f"{safe_name}.json")
            if os.path.exists(meta_path):
                with open(meta_path, "r") as f:
                    meta = json.load(f)
                meta["status"] = "uploaded"
                with open(meta_path, "w") as f:
                    json.dump(meta, f, indent=2)

        except Exception as e:
            print(f"ERROR: {e}")

    print("\n===== 업로드 완료 =====")


if __name__ == "__main__":
    main()
