from __future__ import annotations

import requests
import json
import re
from huggingface_hub import HfApi, hf_hub_url

REPO_ID = "mkd-chanwoo/filtered-datasets-for-koreanLLM"
TARGET_SUBDIR = "science/arxiv"

MAX_FILES = 3
MAX_LINES_PER_FILE = 50
MAX_SAMPLES = 10

PATTERNS = {
    "square": re.compile(r"\[\d+\]"),
    "author_year": re.compile(r"\([A-Z][A-Za-z]+ et al\., \d{4}\)"),
    "references": re.compile(r"\breferences\b", re.I),
    "latex_cite": re.compile(r"\\cite\{.*?\}"),
}


def detect_noise(text: str):
    return {k: bool(p.search(text)) for k, p in PATTERNS.items()}


def get_jsonl_files():
    api = HfApi()
    files = api.list_repo_files(REPO_ID, repo_type="dataset")

    targets = [
        f for f in files
        if f.endswith(".jsonl") and TARGET_SUBDIR in f
    ]

    return sorted(targets)


def read_partial_jsonl(file_path: str):
    url = hf_hub_url(
        repo_id=REPO_ID,
        filename=file_path,
        repo_type="dataset",
    )

    headers = {
        "Range": "bytes=0-200000"  # 앞부분만 읽기 (200KB)
    }

    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()

    lines = resp.text.split("\n")

    count = 0
    for line in lines:
        if not line.strip():
            continue

        try:
            row = json.loads(line)
            yield row
            count += 1
        except:
            continue

        if count >= MAX_LINES_PER_FILE:
            break


def main():
    files = get_jsonl_files()

    if not files:
        print("[ERROR] jsonl 없음")
        return

    print(f"[INFO] found {len(files)} jsonl files")
    for f in files[:10]:
        print(" -", f)

    shown = 0

    for file_path in files[:MAX_FILES]:
        print(f"\n[OPEN] {file_path}")

        for row in read_partial_jsonl(file_path):
            dataset_name = str(row.get("dataset", "")).lower()

            # 🔥 arxiv 필터
            if "arxiv" not in dataset_name:
                continue

            text = str(row.get("text", ""))

            if not text.strip():
                continue

            noise = detect_noise(text)

            print("=" * 100)
            print(f"file    : {file_path}")
            print(f"dataset : {row.get('dataset')}")
            print(f"domain  : {row.get('domain')}")
            print(f"textlen : {len(text)}")
            print(f"noise   : {noise}")
            print("-" * 100)
            print(text[:2000])
            print()

            shown += 1

            if shown >= MAX_SAMPLES:
                print(f"[DONE] shown={shown}")
                return

    print(f"[DONE] shown={shown}")


if __name__ == "__main__":
    main()