#!/usr/bin/env python3
"""
Sample Viewer — pipeline data inspector

Usage:
  python sample_viewer.py stage0          # data/normalized/
  python sample_viewer.py stage1          # data/middle/
  python scripts/sample_viewer.py stage2          # data/stage2/shards/
  python scripts/sample_viewer.py stage2 --full   # 텍스트 전체 출력
"""

import json
import os
import random
import sys

SAMPLE_N = 4
TEXT_LIMIT = 300
FULL_TEXT = "--full" in sys.argv

STAGE_DIRS = {
    "stage0": "data/normalized",
    "stage1": "data/middle",
    "stage2": "data/stage2/shards",
}


# =========================
# Random seek sampling — O(1) per sample regardless of file size
# =========================
def reservoir_sample(path, n):
    size = os.path.getsize(path)
    if size == 0:
        return []

    samples = []
    seen_offsets = set()
    max_attempts = n * 10

    with open(path, "rb") as f:
        for _ in range(max_attempts):
            if len(samples) >= n:
                break

            offset = random.randint(0, max(0, size - 2))
            if offset in seen_offsets:
                continue
            seen_offsets.add(offset)

            f.seek(offset)
            f.readline()  # 현재 위치의 불완전한 줄 버림
            line = f.readline()
            if not line:
                continue
            try:
                doc = json.loads(line.decode("utf-8").strip())
                samples.append(doc)
            except Exception:
                continue

    return samples


# =========================
# Print sample
# =========================
def print_sample(doc, idx):
    text = doc.get("text", "")
    if not FULL_TEXT and len(text) > TEXT_LIMIT:
        text = text[:TEXT_LIMIT] + "..."

    dataset = doc.get("source_name") or doc.get("dataset") or "unknown"
    domain = doc.get("domain", "unknown")

    print(f"  [{idx}] dataset={dataset} | domain={domain}")
    print(f"       {repr(text)}")
    print()


# =========================
# Collect jsonl files grouped by dataset
# =========================
def collect_files(base_dir):
    """
    Returns dict: { label: [file_path, ...] }
    """
    groups = {}

    for root, dirs, files in os.walk(base_dir):
        dirs.sort()
        for fname in sorted(files):
            if not fname.endswith(".jsonl"):
                continue
            path = os.path.join(root, fname)
            rel = os.path.relpath(path, base_dir)
            # use first path component as group label
            parts = rel.split(os.sep)
            label = parts[0].replace(".jsonl", "") if len(parts) == 1 else parts[0]
            groups.setdefault(label, []).append(path)

    return groups


# =========================
# Sample from a group of files
# =========================
def sample_group(files, n):
    all_samples = []
    for path in files:
        s = reservoir_sample(path, n)
        all_samples.extend(s)
    if len(all_samples) <= n:
        return all_samples
    return random.sample(all_samples, n)


# =========================
# Main
# =========================
def main():
    if len(sys.argv) < 2 or sys.argv[1] not in STAGE_DIRS:
        print("Usage: python sample_viewer.py [stage0|stage1|stage2]")
        sys.exit(1)

    stage = sys.argv[1]
    base_dir = STAGE_DIRS[stage]

    if not os.path.exists(base_dir):
        print(f"[ERROR] Directory not found: {base_dir}")
        sys.exit(1)

    print(f"\n===== SAMPLE VIEWER: {stage.upper()} ({base_dir}) =====\n")

    groups = collect_files(base_dir)

    if not groups:
        print("[INFO] No .jsonl files found.")
        sys.exit(0)

    for label, files in sorted(groups.items()):
        total_files = len(files)
        print(f"── {label}  ({total_files} file(s))")

        samples = sample_group(files, SAMPLE_N)

        if not samples:
            print("   (no data)\n")
            continue

        for i, doc in enumerate(samples, 1):
            print_sample(doc, i)

    print("===== END =====\n")


if __name__ == "__main__":
    main()
