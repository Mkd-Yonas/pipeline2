"""
keural-datasets HF 레포 데이터셋별 샘플 뷰어

구조: {날짜}/{도메인}/shard_{bucket}_{idx}.parquet
날짜마다 다른 데이터셋이 있으므로 날짜별로 샤드 1개씩 읽어
dataset별 10개씩 수집 → 로그 파일 저장

Usage:
  python scripts/hf_sample_viewer.py                   # 전체 도메인
  python scripts/hf_sample_viewer.py --domain korean   # 특정 도메인
  python scripts/hf_sample_viewer.py --n 5             # 데이터셋당 샘플 수
  python scripts/hf_sample_viewer.py --out my_log.txt  # 출력 파일 지정
"""

import argparse
import re
from collections import defaultdict
from datetime import datetime
from huggingface_hub import HfApi
from datasets import load_dataset

REPO_ID = "mkd-chanwoo/keural-datasets"
DOMAINS = ["korean", "english", "code", "science"]


def load_token():
    with open(".env") as f:
        for line in f:
            if line.startswith("HF_TOKEN="):
                return line.strip().split("=", 1)[1]
    return None


def group_by_run(domain_files):
    """파일 목록을 run 폴더별로 그룹핑. 경로: shards/{run_YYYYMMDD_HHMMSS}/{domain}/shard_*.parquet"""
    groups = defaultdict(list)
    for f in domain_files:
        parts = f.split("/")
        # parts[0]=shards, parts[1]=run_YYYYMMDD_HHMMSS
        run_key = parts[1] if len(parts) >= 4 else "unknown"
        groups[run_key].append(f)
    return groups


def get_first_shard(files):
    """shard_0_0 우선, 없으면 정렬 후 첫번째"""
    for f in sorted(files):
        if re.search(r"shard_0_0\.parquet$", f):
            return f
    return sorted(files)[0]


def read_shard(shard_path, token):
    """샤드에서 전체 rows 읽기"""
    ds = load_dataset(
        REPO_ID,
        data_files=[shard_path],
        split="train",
        streaming=True,
        use_auth_token=token,
    )
    return list(ds)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--domain", default=None)
    parser.add_argument("--n", type=int, default=10, help="데이터셋당 샘플 수 (기본 10)")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    token = load_token()
    domains = [args.domain] if args.domain else DOMAINS

    if args.out is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        args.out = f"sample_log_{ts}.txt"

    api = HfApi(token=token)
    all_files = list(api.list_repo_files(repo_id=REPO_ID, repo_type="dataset"))

    with open(args.out, "w", encoding="utf-8") as log:
        log.write(f"keural-datasets 샘플 로그\n")
        log.write(f"생성: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        log.write(f"데이터셋당 샘플 수: {args.n}\n")
        log.write("=" * 80 + "\n\n")

        for domain in domains:
            domain_files = [f for f in all_files if f"/{domain}/" in f and f.endswith(".parquet")]
            if not domain_files:
                print(f"[WARN] {domain} 파일 없음")
                continue

            # run 폴더별 그룹핑 → 각 run에서 샤드 1개씩 선택
            run_groups = group_by_run(domain_files)
            collected = {}  # {dataset: [row, ...]}

            print(f"\n[{domain}] {len(run_groups)}개 run 처리 시작...")

            for run, files in sorted(run_groups.items()):
                shard = get_first_shard(files)
                print(f"  {run}: {shard.split('/')[-1]} 읽는 중...")
                try:
                    rows = read_shard(shard, token)
                    for row in rows:
                        src = row.get("dataset", "unknown")
                        if src not in collected:
                            collected[src] = []
                        if len(collected[src]) < args.n:
                            collected[src].append(row)
                except Exception as e:
                    print(f"  [SKIP] {shard}: {e}")
                    continue

            print(f"[{domain}] 총 {len(collected)}개 데이터셋 수집 완료")

            log.write(f"\n{'#' * 80}\n")
            log.write(f"# 도메인: {domain.upper()}  ({len(collected)}개 데이터셋)\n")
            log.write(f"{'#' * 80}\n\n")

            for src_name, rows in sorted(collected.items()):
                log.write(f"\n{'=' * 60}\n")
                log.write(f"  데이터셋: {src_name}  ({len(rows)}개 샘플)\n")
                log.write(f"{'=' * 60}\n\n")
                for i, row in enumerate(rows):
                    log.write(f"--- 샘플 {i+1} ---\n")
                    log.write(f"[text]\n{row.get('text', '')}\n\n")
                    for k, v in row.items():
                        if k == "text":
                            continue
                        log.write(f"[{k}] {v}\n")
                    log.write("\n")

    print(f"\n로그 저장: {args.out}")


if __name__ == "__main__":
    main()
