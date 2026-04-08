"""
Uploaded Final Report

Modes
1) Default:
   - Read upload_stats_all.jsonl
   - Report cumulative uploaded tokens across all successful uploads

2) --run-tag run_YYYYMMDD_HHMMSS:
   - Read upload_stats_<run_tag>.jsonl
   - Report only that single run

Usage:
  python scripts/uploaded_report.py
  python scripts/uploaded_report.py --save
  python scripts/uploaded_report.py --run-tag run_20260406_163613
  python scripts/uploaded_report.py --run-tag run_20260406_163613 --save
"""

import json
import os
import sys
from datetime import datetime, timezone, timedelta


KST = timezone(timedelta(hours=9))
UPLOAD_STATS_ALL_PATH = "upload_stats_all.jsonl"


def now_kst() -> str:
    return datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S KST")


def human_tokens(n: int) -> str:
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.2f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def parse_run_tag() -> str | None:
    if "--run-tag" in sys.argv:
        idx = sys.argv.index("--run-tag")
        if idx + 1 < len(sys.argv):
            return sys.argv[idx + 1]
        raise ValueError("--run-tag value is missing")
    return None


def get_single_run_stats_path(run_tag: str) -> str:
    return f"upload_stats_{run_tag}.jsonl"


def empty_summary(run_tag: str | None = None) -> dict:
    return {
        "run_tag": run_tag,
        "rows_kept": 0,
        "rows_filtered_out": 0,
        "bad_lines": 0,
        "tokens_kept": 0,
        "tokens_filtered_out": 0,
        "domains": {},
        "datasets": {},
        "english_filter_enabled": False,
        "min_conf": None,
    }


def ensure_domain(summary: dict, domain: str) -> None:
    if domain not in summary["domains"]:
        summary["domains"][domain] = {
            "files": 0,
            "rows_kept": 0,
            "rows_filtered_out": 0,
            "bad_lines": 0,
            "tokens_kept": 0,
            "tokens_filtered_out": 0,
        }


def ensure_dataset(summary: dict, dataset: str) -> None:
    if dataset not in summary["datasets"]:
        summary["datasets"][dataset] = {
            "tokens_kept": 0,
            "tokens_filtered_out": 0,
        }


def accumulate_row_into_summary(summary: dict, row: dict, count_file: bool = True) -> None:
    rows_kept = int(row.get("rows_kept", 0) or 0)
    rows_filtered_out = int(row.get("rows_filtered_out", 0) or 0)
    bad_lines = int(row.get("bad_lines", 0) or 0)
    tokens_kept = int(row.get("tokens_kept", 0) or 0)
    tokens_filtered_out = int(row.get("tokens_filtered_out", 0) or 0)

    summary["rows_kept"] += rows_kept
    summary["rows_filtered_out"] += rows_filtered_out
    summary["bad_lines"] += bad_lines
    summary["tokens_kept"] += tokens_kept
    summary["tokens_filtered_out"] += tokens_filtered_out

    if row.get("english_filter"):
        summary["english_filter_enabled"] = True
        if summary["min_conf"] is None:
            summary["min_conf"] = row.get("min_conf")

    domain = str(row.get("domain", "unknown"))
    ensure_domain(summary, domain)

    d = summary["domains"][domain]
    if count_file:
        d["files"] += 1
    d["rows_kept"] += rows_kept
    d["rows_filtered_out"] += rows_filtered_out
    d["bad_lines"] += bad_lines
    d["tokens_kept"] += tokens_kept
    d["tokens_filtered_out"] += tokens_filtered_out

    ds_kept = row.get("dataset_tokens_kept", {}) or {}
    ds_filtered = row.get("dataset_tokens_filtered", {}) or {}

    for ds, val in ds_kept.items():
        ds = str(ds)
        ensure_dataset(summary, ds)
        summary["datasets"][ds]["tokens_kept"] += int(val or 0)

    for ds, val in ds_filtered.items():
        ds = str(ds)
        ensure_dataset(summary, ds)
        summary["datasets"][ds]["tokens_filtered_out"] += int(val or 0)


def load_summary_from_jsonl(path: str, run_tag: str | None = None) -> dict:
    summary = empty_summary(run_tag=run_tag)

    if not os.path.exists(path):
        return summary

    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            accumulate_row_into_summary(summary, row, count_file=True)

    return summary


def render_single_summary(summary: dict, title: str) -> list[str]:
    lines: list[str] = []

    lines.append(f"## {title}")
    if summary.get("run_tag"):
        lines.append(f"  run_tag           : {summary['run_tag']}")
    lines.append(f"  english_filter    : {summary['english_filter_enabled']}")
    lines.append(f"  min_conf          : {summary['min_conf']}")
    lines.append(f"  rows_kept         : {summary['rows_kept']:,}")
    lines.append(f"  rows_filtered_out : {summary['rows_filtered_out']:,}")
    lines.append(f"  bad_lines         : {summary['bad_lines']:,}")
    lines.append(f"  tokens_kept       : {human_tokens(summary['tokens_kept'])}")
    lines.append(f"  tokens_filtered   : {human_tokens(summary['tokens_filtered_out'])}")
    lines.append("")

    if summary["domains"]:
        lines.append("## Tokens by Domain")
        for domain, stats in sorted(
            summary["domains"].items(),
            key=lambda x: -x[1]["tokens_kept"],
        ):
            lines.append(
                f"  {domain:<10} kept={human_tokens(stats['tokens_kept']):>10}  "
                f"filtered={human_tokens(stats['tokens_filtered_out']):>10}  "
                f"files={stats['files']}"
            )
        lines.append("")

    if summary["datasets"]:
        lines.append("## Tokens by Dataset")
        for ds, stats in sorted(
            summary["datasets"].items(),
            key=lambda x: -x[1]["tokens_kept"],
        ):
            lines.append(
                f"  {ds:<35} kept={human_tokens(stats['tokens_kept']):>10}  "
                f"filtered={human_tokens(stats['tokens_filtered_out']):>10}"
            )
        lines.append("")

    return lines


def build_report(summary: dict, title: str) -> str:
    lines: list[str] = []
    lines.append("=" * 68)
    lines.append("  UPLOADED FINAL REPORT")
    lines.append(f"  {now_kst()}")
    lines.append("=" * 68)
    lines.append("")
    lines.extend(render_single_summary(summary, title))
    lines.append("=" * 68)
    return "\n".join(lines)


def main() -> None:
    save = "--save" in sys.argv
    requested_run_tag = parse_run_tag()

    if requested_run_tag:
        path = get_single_run_stats_path(requested_run_tag)
        if not os.path.exists(path):
            print(f"[ERROR] {path} not found")
            sys.exit(1)

        summary = load_summary_from_jsonl(path, run_tag=requested_run_tag)
        report = build_report(summary, "Single Run Summary")
        out_name = f"uploaded_report_{requested_run_tag}.txt"

    else:
        if not os.path.exists(UPLOAD_STATS_ALL_PATH):
            print(f"[ERROR] {UPLOAD_STATS_ALL_PATH} not found")
            sys.exit(1)

        summary = load_summary_from_jsonl(UPLOAD_STATS_ALL_PATH, run_tag=None)
        report = build_report(summary, "All Uploaded Summary")
        out_name = "uploaded_report_all.txt"

    print(report)

    if save:
        out_dir = "logs/uploaded_reports"
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, out_name)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"\n[Saved] {out_path}")


if __name__ == "__main__":
    main()