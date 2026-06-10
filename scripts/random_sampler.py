"""
keural-datasets 완전 랜덤 샘플러

=== 샘플링 전략 (완전 랜덤) ===

  HF 레포 경로 구조:
    shards/{run_YYYYMMDD_HHMMSS}/{domain}/shard_{bucket}_{idx}.parquet
    └─ 526개 샤드 (code 110, english 208, korean 128, science 80)

  랜덤성 보장 2단계:
    1. 샤드 레벨: 전체 526개 샤드 목록을 random.shuffle() → 방문 순서 랜덤
    2. 행 레벨  : 각 샤드 로드 후 pandas.sample() → 샤드 내 행 완전 랜덤
  → 모든 행이 동등한 선택 확률을 가짐 (uniform random sampling)

  다운로드:
    hf_hub_download()로 샤드 전체를 로컬 캐시에 저장 후 parquet 읽기.
    한 번 다운받으면 ~/.cache/huggingface/hub/ 에 캐시되어 재실행 시 빠름.
    기본 설정(--n-shards 20)에서 첫 실행 시 약 1.2GB 다운로드.

Usage:
  python scripts/random_sampler.py                         # 100MB, 시드 랜덤 생성
  python scripts/random_sampler.py --target-mb 50          # 목표 크기 변경
  python scripts/random_sampler.py --out my_sample.jsonl   # 출력 파일 지정
  python scripts/random_sampler.py --seed 42               # 재현 가능 시드
  python scripts/random_sampler.py --n-shards 50           # 샘플링할 샤드 수 (기본 20)
  python scripts/random_sampler.py --domain korean         # 특정 도메인만

출력 형식: JSONL (1줄 = 1 row JSON)
출력 필드: id, text, dataset, domain, tokens_count, char_count, timestamp
"""

import argparse
import json
import os
import random
import sys
from collections import Counter
from datetime import datetime

import pandas as pd
from huggingface_hub import HfApi, hf_hub_download

REPO_ID = "mkd-chanwoo/keural-datasets"
DEFAULT_TARGET_MB = 500
DEFAULT_N_SHARDS = 20


def load_token():
    if os.path.exists(".env"):
        with open(".env") as f:
            for line in f:
                if line.startswith("HF_TOKEN="):
                    return line.strip().split("=", 1)[1].strip()
    return os.environ.get("HF_TOKEN")


def list_all_shards(api, domain_filter=None):
    """HF 레포에서 parquet 샤드 경로 목록 반환"""
    all_files = list(api.list_repo_files(repo_id=REPO_ID, repo_type="dataset"))
    shards = [f for f in all_files if f.endswith(".parquet")]
    if domain_filter:
        shards = [f for f in shards if f"/{domain_filter}/" in f]
    return shards


def sample_shard(shard_path, token, n_rows, rng_seed):
    """
    샤드 1개를 다운받아 n_rows 행을 완전 랜덤 추출.
    hf_hub_download는 캐시를 사용하므로 중복 다운로드 없음.
    """
    local_path = hf_hub_download(
        repo_id=REPO_ID,
        filename=shard_path,
        repo_type="dataset",
        token=token,
    )
    df = pd.read_parquet(local_path)
    n = min(n_rows, len(df))
    return df.sample(n=n, random_state=rng_seed).to_dict(orient="records")


def main():
    parser = argparse.ArgumentParser(description="keural-datasets 완전 랜덤 샘플러")
    parser.add_argument("--target-mb", type=float, default=DEFAULT_TARGET_MB,
                        help=f"목표 출력 크기 MB (기본 {DEFAULT_TARGET_MB})")
    parser.add_argument("--out", default=None,
                        help="출력 JSONL 파일 경로 (기본: random_sample_TIMESTAMP.jsonl)")
    parser.add_argument("--seed", type=int, default=None,
                        help="랜덤 시드 — 미지정 시 매번 다른 시드 (재현 불가)")
    parser.add_argument("--n-shards", type=int, default=DEFAULT_N_SHARDS,
                        help=f"샘플링할 샤드 수 (기본 {DEFAULT_N_SHARDS}, 많을수록 다양하나 다운로드 증가)")
    parser.add_argument("--domain", default=None,
                        choices=["korean", "english", "code", "science"],
                        help="특정 도메인만 샘플링 (기본: 전체)")
    args = parser.parse_args()

    # 시드 설정
    seed = args.seed if args.seed is not None else random.randint(0, 2 ** 31)
    rng = random.Random(seed)
    print(f"[INFO] 랜덤 시드: {seed}")
    print(f"       재현하려면: --seed {seed}")

    if args.out is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        os.makedirs("scripts/sample", exist_ok=True)
        args.out = f"scripts/sample/random_sample_{ts}.jsonl"

    token = load_token()
    if not token:
        print("[ERROR] HF 토큰 없음 — .env에 HF_TOKEN= 추가 또는 HF_TOKEN 환경변수 설정", file=sys.stderr)
        sys.exit(1)

    api = HfApi(token=token)

    # 전체 샤드 목록 수집
    print("[INFO] 샤드 목록 수집 중...")
    all_shards = list_all_shards(api, domain_filter=args.domain)
    domain_counts = Counter(f.split("/")[2] for f in all_shards)
    print(f"[INFO] 사용 가능 샤드: {len(all_shards)}개 {dict(domain_counts)}")

    # 완전 랜덤 셔플 (샤드 선택 편향 제거)
    rng.shuffle(all_shards)

    # 샘플링할 샤드 선택 (셔플 후 앞에서 n_shards개)
    n_shards = min(args.n_shards, len(all_shards))
    selected_shards = all_shards[:n_shards]
    print(f"[INFO] 선택된 샤드: {n_shards}개 (예상 다운로드: ~{n_shards * 60:.0f}MB)")

    target_bytes = int(args.target_mb * 1024 * 1024)
    written_bytes = 0
    written_rows = 0

    # 샤드당 목표 행 수: 총 필요 행수를 샤드 수로 나눔
    # (평균 행 크기 4KB 가정 → 100MB ≈ 25,000행 → 샤드당 25000/n_shards)
    # 실제 크기를 보면서 조정되므로 넉넉하게 잡음
    rows_per_shard = max(200, int((target_bytes / 4000) / n_shards) + 200)

    print(f"[INFO] 출력 목표: {args.target_mb}MB → {args.out}")
    print(f"[INFO] 샤드당 최대 샘플: {rows_per_shard}행")
    print()

    with open(args.out, "w", encoding="utf-8") as out_f:
        for i, shard_path in enumerate(selected_shards):
            if written_bytes >= target_bytes:
                break

            progress = written_bytes / target_bytes * 100
            print(f"[{i+1}/{n_shards}] ({progress:.1f}%) {shard_path}")

            try:
                row_seed = rng.randint(0, 2 ** 31)
                rows = sample_shard(shard_path, token, rows_per_shard, row_seed)

                # 행 순서도 랜덤 셔플
                rng.shuffle(rows)

                for row in rows:
                    line = json.dumps(row, ensure_ascii=False) + "\n"
                    encoded = line.encode("utf-8")
                    out_f.write(line)
                    written_bytes += len(encoded)
                    written_rows += 1

                    if written_bytes >= target_bytes:
                        break

            except Exception as e:
                print(f"  [SKIP] {e}")
                continue

    print()
    print("=" * 50)
    print(f"[완료] {args.out}")
    print(f"  총 행 수  : {written_rows:,}")
    print(f"  출력 크기 : {written_bytes / 1024 / 1024:.2f}MB")
    print(f"  방문 샤드 : {i+1}/{n_shards}")
    print(f"  랜덤 시드 : {seed}")
    print("=" * 50)


if __name__ == "__main__":
    main()