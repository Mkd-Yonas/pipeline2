"""
Pipeline v2 Daily Progress Report

체크포인트/메타 읽기 전용.

Usage:
  python scripts/daily_report.py
  python scripts/daily_report.py --save   # logs/daily_reports/ 에 저장
"""

import json
import os
import sys
from datetime import datetime, timezone, timedelta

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


# ── Stage 0: Download ──────────────────────────────────────────────────────────
def report_stage0(lines):
    raw_meta_dir = "data/stage0/raw_meta"
    lines.append("## Stage 0 — Download")

    if not os.path.exists(raw_meta_dir):
        lines.append("  (no data yet)")
        lines.append("")
        return

    completed, partial, failed = [], [], []

    for fname in sorted(os.listdir(raw_meta_dir)):
        if not fname.endswith(".json"):
            continue
        meta = load_json(os.path.join(raw_meta_dir, fname))
        if not meta:
            continue
        name   = meta.get("dataset", fname.replace(".json", ""))
        status = meta.get("status", "unknown")
        size   = meta.get("total_size_bytes", 0)
        entry  = f"  {name:<35} {status:<12} {human_size(size)}"

        if status == "completed":
            completed.append(entry)
        elif status == "partial":
            partial.append(entry)
        elif status == "failed":
            failed.append(entry)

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


# ── Phase 1: Normalize + Bucket ───────────────────────────────────────────────
def report_phase1(lines):
    ckpt_dir = "checkpoint/v2/phase1"
    lines.append("## Phase 1 — Normalize + Bucket")

    if not os.path.exists(ckpt_dir):
        lines.append("  (no data yet)")
        lines.append("")
        return

    total_done = 0
    total_written = 0

    for fname in sorted(os.listdir(ckpt_dir)):
        if not fname.endswith(".json"):
            continue
        data = load_json(os.path.join(ckpt_dir, fname))
        if not data:
            continue
        dataset_name  = fname.replace(".json", "")
        phase_done    = data.get("phase_done", False)
        done_files    = len(data.get("done_files", []))
        written       = data.get("total_written", 0)
        status        = "done" if phase_done else "running"
        total_written += written
        if phase_done:
            total_done += 1
        lines.append(f"  {dataset_name:<40} [{status}]  files_done={done_files}  written={written:,}")

    lines.append("")
    lines.append(f"  Datasets done: {total_done}  |  Total written: {total_written:,}")
    lines.append("")


# ── Phase 2: Filter + Dedup + Shard ───────────────────────────────────────────
def report_phase2(lines):
    ckpt_dir    = "checkpoint/v2/phase2"
    result_dir  = "checkpoint/v2/results"
    report_dir  = "evidence/reports/v2"
    lines.append("## Phase 2 — Filter + Dedup + Shard")

    if not os.path.exists(ckpt_dir):
        lines.append("  (no data yet)")
        lines.append("")
        return

    # 버킷별 집계
    total_buckets = 0
    done_buckets  = 0
    total_stats   = {
        "input": 0, "quality_fail": 0, "lang_fail": 0,
        "toxic_fail": 0, "exact_dup": 0, "near_dup": 0,
        "audit_fail": 0, "final": 0,
    }
    domain_tokens  = {}
    dataset_tokens = {}

    for fname in sorted(os.listdir(ckpt_dir)):
        if not fname.endswith(".ckpt"):
            continue
        total_buckets += 1
        data = load_json(os.path.join(ckpt_dir, fname))
        if not data:
            continue
        if data.get("done"):
            done_buckets += 1
        for k in total_stats:
            total_stats[k] += data.get("stats", {}).get(k, 0)
        for d, t in data.get("domain_tokens", {}).items():
            domain_tokens[d] = domain_tokens.get(d, 0) + t
        for ds, t in data.get("dataset_tokens", {}).items():
            dataset_tokens[ds] = dataset_tokens.get(ds, 0) + t

    lines.append(f"  Buckets done : {done_buckets} / {total_buckets}")
    lines.append("")

    if any(v > 0 for v in total_stats.values()):
        lines.append("  [Processing Stats]")
        lines.append(
            f"  input={total_stats['input']:,}  final={total_stats['final']:,}  "
            f"quality_fail={total_stats['quality_fail']:,}  lang_fail={total_stats['lang_fail']:,}  "
            f"toxic_fail={total_stats['toxic_fail']:,}  "
            f"exact_dup={total_stats['exact_dup']:,}  near_dup={total_stats['near_dup']:,}  "
            f"audit_fail={total_stats['audit_fail']:,}"
        )
        lines.append("")

    # domain token progress
    if domain_tokens:
        targets = {}
        try:
            import yaml
            with open("config/pipeline_config.yaml") as f:
                cfg = yaml.safe_load(f)
            targets = cfg.get("domains", {})
        except Exception:
            pass

        lines.append("  [Token Progress by Domain]")
        for domain, tokens in sorted(domain_tokens.items()):
            target  = targets.get(domain, 0)
            pct     = (tokens / target * 100) if target > 0 else 0
            bar_len = int(pct / 5)
            bar     = "#" * min(bar_len, 20) + "-" * max(20 - bar_len, 0)
            lines.append(
                f"  {domain:<10} [{bar}] {pct:5.1f}%  "
                f"{human_tokens(tokens)} / {human_tokens(target)}"
            )
        lines.append("")

    if dataset_tokens:
        lines.append("  [Tokens by Dataset]")
        for ds, tokens in sorted(dataset_tokens.items(), key=lambda x: -x[1]):
            lines.append(f"  {ds:<40} {human_tokens(tokens)}")
        lines.append("")

    # 데이터셋별 완료 리포트
    if os.path.exists(report_dir):
        report_files = [f for f in os.listdir(report_dir) if f.endswith(".json")]
        if report_files:
            lines.append(f"  [Completed Datasets ({len(report_files)})]")
            for fname in sorted(report_files):
                data = load_json(os.path.join(report_dir, fname))
                if not data:
                    continue
                dataset = data.get("dataset", fname.replace(".json", ""))
                final   = data.get("stats", {}).get("final", 0)
                ts      = data.get("timestamp", "")[:19]
                lines.append(f"  {dataset:<40} final={final:,}  ({ts})")
            lines.append("")


# ── Pipeline Progress ──────────────────────────────────────────────────────────
def report_pipeline_progress(lines):
    progress_path = "checkpoint/v2/pipeline_progress.json"
    lines.append("## Pipeline Progress")

    progress = load_json(progress_path)
    if not progress:
        lines.append("  (no data yet)")
        lines.append("")
        return

    for name, state in progress.items():
        stage0 = state.get("stage0", "-")
        v2     = state.get("v2", "-")
        done   = "✓" if state.get("v2") == "done" else " "
        lines.append(f"  [{done}] {name:<40} stage0={stage0:<8} v2={v2}")

    total = len(progress)
    done  = sum(1 for s in progress.values() if s.get("v2") == "done")
    lines.append("")
    lines.append(f"  Total: {done}/{total} datasets complete")
    lines.append("")


# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    save = "--save" in sys.argv

    lines = []
    lines.append("=" * 60)
    lines.append("  PIPELINE v2 PROGRESS REPORT")
    lines.append(f"  {now_kst()}")
    lines.append("=" * 60)
    lines.append("")

    report_pipeline_progress(lines)
    report_stage0(lines)
    report_phase1(lines)
    report_phase2(lines)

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
