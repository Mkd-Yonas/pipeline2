"""
Daily Progress Report
Reads pipeline state from checkpoints, metadata, and reports — read-only, fully independent.

Usage:
  python daily_report.py
  python daily_report.py --save   # also saves report to logs/daily_reports/
"""

import json
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

KST = timezone(timedelta(hours=9))


def now_kst():
    return datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S KST")


def kst_today():
    return datetime.now(KST).strftime("%Y-%m-%d")


def human_size(n):
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.2f} GB"
    elif n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.2f} MB"
    elif n >= 1024:
        return f"{n / 1024:.2f} KB"
    return f"{int(n)} B"


def human_tokens(n):
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.2f}B"
    elif n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    elif n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def load_jsonl_last(path):
    """Load last line of a JSONL file."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            last = None
            for line in f:
                line = line.strip()
                if line:
                    try:
                        last = json.loads(line)
                    except Exception:
                        pass
            return last
    except Exception:
        return None


# =========================
# Stage 0: Download
# =========================
def report_stage0(lines):
    raw_meta_dir = "data/raw_meta"
    lines.append("## Stage 0 — Download")

    if not os.path.exists(raw_meta_dir):
        lines.append("  (no data yet)")
        lines.append("")
        return

    completed, partial, failed, pending = [], [], [], []

    for fname in sorted(os.listdir(raw_meta_dir)):
        if not fname.endswith(".json"):
            continue
        meta = load_json(os.path.join(raw_meta_dir, fname))
        if not meta:
            continue
        name = meta.get("dataset", fname.replace(".json", ""))
        status = meta.get("status", "unknown")
        size = meta.get("total_size_bytes", 0)

        entry = f"  {name:<35} {status:<12} {human_size(size)}"

        if status == "completed":
            completed.append(entry)
        elif status == "partial":
            partial.append(entry)
        elif status == "failed":
            failed.append(entry)
        else:
            pending.append(entry)

    lines.append(f"  Completed : {len(completed)}")
    lines.append(f"  Partial   : {len(partial)}")
    lines.append(f"  Failed    : {len(failed)}")
    lines.append("")

    if completed:
        lines.append("  [Completed]")
        lines.extend(completed)
    if partial:
        lines.append("  [In Progress]")
        lines.extend(partial)
    if failed:
        lines.append("  [Failed]")
        lines.extend(failed)

    lines.append("")


# =========================
# Stage 0.5: Normalization
# =========================
def report_stage05(lines):
    norm_meta_dir = "data/normalized_meta"
    ckpt_dir = "checkpoint/download_checkpoint"
    lines.append("## Stage 0.5 — Normalization")

    if not os.path.exists(norm_meta_dir):
        lines.append("  (no data yet)")
        lines.append("")
        return

    for fname in sorted(os.listdir(norm_meta_dir)):
        if not fname.endswith(".jsonl"):
            continue
        path = os.path.join(norm_meta_dir, fname)
        last = load_jsonl_last(path)
        if not last:
            continue
        name = last.get("dataset", fname.replace(".jsonl", ""))
        stats = last.get("stats", {})
        written = stats.get("written", 0)
        total = stats.get("total_seen", 0)
        lines.append(f"  {name:<35} written={written:>8,}  seen={total:>8,}")

    lines.append("")


# =========================
# Stage 1
# =========================
def report_stage1(lines):
    report_dir = "evidence/reports/stage1_reports"
    lines.append("## Stage 1 — Filter Pipeline")

    if not os.path.exists(report_dir):
        lines.append("  (no data yet)")
        lines.append("")
        return

    files = [f for f in os.listdir(report_dir) if f.endswith(".json")]
    if not files:
        lines.append("  (no reports yet)")
        lines.append("")
        return

    total_processed = 0
    total_passed = 0

    for fname in sorted(files):
        data = load_json(os.path.join(report_dir, fname))
        if not data:
            continue
        name = data.get("dataset", fname.replace(".json", ""))
        processed = data.get("processed", 0)
        non_text = data.get("non_text", 0)
        norm_fail = data.get("norm_fail", 0)
        quality = data.get("quality", 0)
        lang_low = data.get("lang_low", 0)
        toxic = data.get("toxic", 0)
        passed = processed
        total_in = processed + non_text + norm_fail + quality + lang_low + toxic
        pass_rate = (passed / total_in * 100) if total_in > 0 else 0

        lines.append(f"  {name:<35} in={total_in:>8,}  passed={passed:>8,}  ({pass_rate:.1f}%)")
        lines.append(f"    filters: non_text={non_text}  norm_fail={norm_fail}  quality={quality}  lang={lang_low}  toxic={toxic}")

        total_processed += total_in
        total_passed += passed

    lines.append("")
    lines.append(f"  TOTAL  in={total_processed:,}  passed={total_passed:,}")
    lines.append("")


# =========================
# Stage 2
# =========================
def report_stage2(lines):
    ckpt_dir = "checkpoint/stage2_checkpoint"
    bucket_dir = "data/stage2/buckets"
    report_path = "evidence/reports/stage2/stage2_report.jsonl"
    routing_flag = os.path.join(bucket_dir, "routing_done.flag")
    clearing_flag = os.path.join(bucket_dir, "clearing_done.flag")

    lines.append("## Stage 2 — Dedup + Shard")

    # routing status
    if os.path.exists(routing_flag):
        lines.append("  Routing   : DONE")
    elif os.path.exists(clearing_flag):
        lines.append("  Routing   : IN PROGRESS")
    else:
        lines.append("  Routing   : NOT STARTED")

    # bucket progress
    total_buckets = 0
    done_buckets = 0
    in_progress = 0

    domain_tokens = {}
    dataset_tokens = {}
    total_stats = {"input": 0, "id_dup": 0, "exact_dup": 0, "near_dup": 0, "audit_fail": 0, "final": 0}

    if os.path.exists(ckpt_dir):
        for fname in os.listdir(ckpt_dir):
            if not fname.endswith(".ckpt"):
                continue
            total_buckets += 1
            data = load_json(os.path.join(ckpt_dir, fname))
            if not data:
                continue
            if data.get("done"):
                done_buckets += 1
            else:
                in_progress += 1

            for d, t in data.get("domain_tokens", {}).items():
                domain_tokens[d] = domain_tokens.get(d, 0) + t
            for ds, t in data.get("dataset_tokens", {}).items():
                dataset_tokens[ds] = dataset_tokens.get(ds, 0) + t
            for k in total_stats:
                total_stats[k] += data.get("stats", {}).get(k, 0)

    # bucket count from bucket dir
    if os.path.exists(bucket_dir):
        bucket_files = [f for f in os.listdir(bucket_dir) if f.startswith("bucket_") and f.endswith(".jsonl")]
        total_bucket_files = len(bucket_files)
    else:
        total_bucket_files = 0

    lines.append(f"  Buckets : {done_buckets} done / {total_bucket_files} total  ({in_progress} in progress)")
    lines.append("")

    # stats
    if any(v > 0 for v in total_stats.values()):
        lines.append("  [Processing Stats]")
        lines.append(f"  input={total_stats['input']:,}  final={total_stats['final']:,}  "
                     f"id_dup={total_stats['id_dup']:,}  exact_dup={total_stats['exact_dup']:,}  "
                     f"near_dup={total_stats['near_dup']:,}  audit_fail={total_stats['audit_fail']:,}")
        lines.append("")

    # domain tokens
    if domain_tokens:
        # load targets from pipeline_config.yaml
        targets = {}
        try:
            import re
            with open("config/pipeline_config.yaml", "r") as f:
                content = f.read()
            in_domains = False
            for line in content.splitlines():
                if line.strip() == "domains:":
                    in_domains = True
                    continue
                if in_domains:
                    m = re.match(r"\s+(\w+):\s*(\d+)", line)
                    if m:
                        targets[m.group(1)] = int(m.group(2))
                    elif line.strip() and not line.startswith(" "):
                        in_domains = False
        except Exception:
            targets = {"english": 175_000_000_000, "korean": 175_000_000_000, "code": 75_000_000_000, "science": 75_000_000_000}

        lines.append("  [Token Progress]")
        for domain, tokens in sorted(domain_tokens.items()):
            target = targets.get(domain, 0)
            pct = (tokens / target * 100) if target > 0 else 0
            bar_len = int(pct / 5)
            bar = "#" * bar_len + "-" * (20 - bar_len)
            lines.append(f"  {domain:<10} [{bar}] {pct:5.1f}%  {human_tokens(tokens)} / {human_tokens(target)}")
        lines.append("")

    # dataset tokens
    if dataset_tokens:
        lines.append("  [Tokens by Dataset]")
        for ds, tokens in sorted(dataset_tokens.items(), key=lambda x: -x[1]):
            lines.append(f"  {ds:<35} {human_tokens(tokens)}")
        lines.append("")

    # final report
    if os.path.exists(report_path):
        last = load_jsonl_last(report_path)
        if last:
            ts = last.get("timestamp", "")
            lines.append(f"  Last report: {ts}")
    lines.append("")


# =========================
# Main
# =========================
def main():
    save = "--save" in sys.argv

    lines = []
    lines.append("=" * 60)
    lines.append(f"  DAILY PIPELINE PROGRESS REPORT")
    lines.append(f"  {now_kst()}")
    lines.append("=" * 60)
    lines.append("")

    report_stage0(lines)
    report_stage05(lines)
    report_stage1(lines)
    report_stage2(lines)

    lines.append("=" * 60)

    report = "\n".join(lines)
    print(report)

    if save:
        out_dir = "logs/daily_reports"
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, f"report_{kst_today()}.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"\n[Saved] {out_path}")


if __name__ == "__main__":
    main()
