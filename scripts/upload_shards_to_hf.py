import os
from huggingface_hub import HfApi
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))


def get_run_tag():
    return datetime.now(KST).strftime("run_%Y%m%d_%H%M%S")


def load_token():
    with open(".env") as f:
        for line in f:
            if line.startswith("HF_TOKEN="):
                return line.strip().split("=", 1)[1]
    return None


REPO_ID = "mkd-chanwoo/keural-datasets"
SHARDS_DIR = "data/stage2/shards"
STAGE2_REPORT_DIR = "evidence/reports/stage2"
AUDIT_REPORT_DIR = "evidence/reports/audit"


# =========================
# SHARDS 업로드
# =========================
def upload_shards(api, run_tag):
    if not os.path.exists(SHARDS_DIR):
        print(f"[SKIP] 디렉토리 없음: {SHARDS_DIR}")
        return

    domains = [
        d for d in sorted(os.listdir(SHARDS_DIR))
        if os.path.isdir(os.path.join(SHARDS_DIR, d))
    ]

    if not domains:
        print("[SKIP] 업로드할 shard 없음")
        return

    for domain in domains:
        local_domain_path = os.path.join(SHARDS_DIR, domain)
        repo_path = f"shards/{run_tag}/{domain}"

        print(f"[UPLOAD] {repo_path}", flush=True)

        try:
            api.upload_folder(
                folder_path=local_domain_path,
                repo_id=REPO_ID,
                repo_type="dataset",
                path_in_repo=repo_path,
            )
            print(f"[DONE] {repo_path}")
        except Exception as e:
            print(f"[ERROR] {repo_path}: {e}")


# =========================
# REPORT 업로드
# =========================
def upload_reports(api, run_tag):
    report_targets = [
        ("stage2", STAGE2_REPORT_DIR, f"reports/stage2/{run_tag}"),
        ("audit", AUDIT_REPORT_DIR, f"reports/audit/{run_tag}"),
    ]

    for label, local_dir, repo_dir in report_targets:
        if not os.path.exists(local_dir):
            print(f"[SKIP] 디렉토리 없음: {local_dir}")
            continue

        files = [
            f for f in sorted(os.listdir(local_dir))
            if os.path.isfile(os.path.join(local_dir, f))
        ]

        if not files:
            print(f"[SKIP] 업로드할 {label} report 없음")
            continue

        print(f"\n[{label}] {len(files)}개 파일")

        for fname in files:
            repo_path = f"{repo_dir}/{fname}"
            local_path = os.path.join(local_dir, fname)

            print(f"[UPLOAD] {repo_path}", end=" ... ", flush=True)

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
    if not token:
        raise ValueError("HF_TOKEN not found")

    api = HfApi(token=token)
    run_tag = get_run_tag()

    print(f"\n[INFO] repo: {REPO_ID}")
    print(f"[INFO] run tag: {run_tag}")

    upload_shards(api, run_tag)
    upload_reports(api, run_tag)

    print("\n===== STAGE2 업로드 완료 =====")


if __name__ == "__main__":
    main()