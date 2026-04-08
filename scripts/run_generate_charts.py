import os
import json
import csv
from collections import defaultdict, Counter
import matplotlib.pyplot as plt
import glob

# -------------------------
# 경로 설정
# -------------------------
STAGE1_DIR = "evidence/reports/stage1_reports"
STAGE2_REPORT = "evidence/reports/stage2/stage2_report.jsonl"
DATASET_META = "data/metadata/dataset_meta.jsonl"
CHECKPOINT_PATH = "checkpoint/globalcheckpoint/global_checkpoint.json"
META_DIR = "data/metadata"
OUTPUT_DIR = "evidence/charts"
UPLOAD_STATS_PATH = "upload_stats_all.jsonl"

os.makedirs(OUTPUT_DIR, exist_ok=True)


# -------------------------
# 0. Tokens per Dataset
# -------------------------
def plot_dataset_tokens():
    if not os.path.exists(DATASET_META):
        print("[SKIP] dataset_meta.jsonl not found")
        return

    dataset_tokens = {}
    with open(DATASET_META) as f:
        for line in f:
            data = json.loads(line)
            dataset_tokens[data["dataset"]] = data["total_tokens"]

    labels = list(dataset_tokens.keys())
    values = list(dataset_tokens.values())

    plt.figure(figsize=(12, 5))
    plt.bar(labels, values)
    plt.xticks(rotation=30, ha="right")
    plt.title("Tokens per Dataset")
    plt.ylabel("Tokens")
    plt.tight_layout()
    plt.savefig(f"{OUTPUT_DIR}/dataset_tokens.png")
    plt.close()
    print("[CHART] dataset_tokens.png")


# -------------------------
# 1. Stage1 Dataset Bar (cleaned vs raw)
# -------------------------
def plot_stage1_dataset():
    if not os.path.exists(STAGE1_DIR):
        print("[SKIP] stage1_reports not found")
        return

    datasets, processed, filtered = [], [], []

    for file in sorted(os.listdir(STAGE1_DIR)):
        if not file.endswith(".json"):
            continue
        with open(os.path.join(STAGE1_DIR, file)) as f:
            data = json.load(f)
        datasets.append(data["dataset"])
        processed.append(data["processed"])
        filtered.append(
            data.get("quality", 0) + data.get("lang_low", 0) + data.get("toxic", 0)
        )

    x = range(len(datasets))
    plt.figure(figsize=(12, 5))
    plt.bar(x, processed, label="processed")
    plt.bar(x, filtered, label="filtered")
    plt.xticks(x, datasets, rotation=30, ha="right")
    plt.legend()
    plt.title("Cleaned vs Raw Documents per Dataset")
    plt.ylabel("Document count")
    plt.tight_layout()
    plt.savefig(f"{OUTPUT_DIR}/dataset_processing.png")
    plt.close()
    print("[CHART] dataset_processing.png")


# -------------------------
# 2. Filter Breakdown (pie)
# -------------------------
def plot_filter_breakdown():
    if not os.path.exists(STAGE1_DIR):
        print("[SKIP] stage1_reports not found")
        return

    total = Counter()
    for file in os.listdir(STAGE1_DIR):
        if not file.endswith(".json"):
            continue
        with open(os.path.join(STAGE1_DIR, file)) as f:
            data = json.load(f)
        total["quality"] += data.get("quality", 0)
        total["lang_low"] += data.get("lang_low", 0)
        total["toxic"] += data.get("toxic", 0)

    labels = list(total.keys())
    values = list(total.values())

    plt.figure()
    plt.pie(values, labels=labels, autopct="%1.1f%%")
    plt.title("Filter Breakdown (Stage 1)")
    plt.tight_layout()
    plt.savefig(f"{OUTPUT_DIR}/filter_breakdown.png")
    plt.close()
    print("[CHART] filter_breakdown.png")


# -------------------------
# 3. Domain Token Distribution (pie)
# -------------------------
def plot_domain_tokens():
    if not os.path.exists(STAGE2_REPORT):
        print("[SKIP] stage2_report.jsonl not found")
        return

    domain_tokens = {}
    with open(STAGE2_REPORT) as f:
        for line in f:
            try:
                rec = json.loads(line)
                for domain, tokens in rec.get("domain_tokens", {}).items():
                    domain_tokens[domain] = domain_tokens.get(domain, 0) + tokens
            except Exception:
                continue

    if not domain_tokens:
        print("[SKIP] domain_tokens empty")
        return

    labels = list(domain_tokens.keys())
    values = list(domain_tokens.values())

    plt.figure()
    plt.pie(values, labels=labels, autopct="%1.1f%%")
    plt.title("Domain Token Distribution")
    plt.tight_layout()
    plt.savefig(f"{OUTPUT_DIR}/domain_tokens.png")
    plt.close()
    print("[CHART] domain_tokens.png")


# -------------------------
# 4. Stage2 Status Distribution (pie)
# -------------------------
def plot_status_distribution():
    if not os.path.exists(STAGE2_REPORT):
        print("[SKIP] stage2_report.jsonl not found")
        return

    total = Counter()
    with open(STAGE2_REPORT) as f:
        for line in f:
            data = json.loads(line)
            for k, v in data.get("summary", {}).items():
                if k != "input":
                    total[k] += v

    labels = list(total.keys())
    values = list(total.values())

    plt.figure()
    plt.pie(values, labels=labels, autopct="%1.1f%%")
    plt.title("Stage2 Status Distribution (all datasets)")
    plt.tight_layout()
    plt.savefig(f"{OUTPUT_DIR}/status_distribution.png")
    plt.close()
    print("[CHART] status_distribution.png")


# -------------------------
# 5. Token Length Distribution (histogram)
# -------------------------
def plot_token_histogram():
    if not os.path.exists(STAGE2_REPORT):
        print("[SKIP] stage2_report.jsonl not found")
        return

    datasets, avg_tokens = [], []

    with open(STAGE2_REPORT) as f:
        for line in f:
            try:
                rec = json.loads(line)
                final = rec.get("summary", {}).get("final", 0)
                if final == 0:
                    continue
                for ds, tok in rec.get("dataset_tokens", {}).items():
                    datasets.append(ds)
                    avg_tokens.append(tok / final)
            except Exception:
                continue

    if not datasets:
        print("[SKIP] no data in stage2_report")
        return

    x = range(len(datasets))
    plt.figure(figsize=(12, 5))
    plt.bar(x, avg_tokens)
    plt.xticks(x, datasets, rotation=30, ha="right")
    plt.title("Average Tokens per Document by Dataset")
    plt.ylabel("Avg tokens / doc")
    plt.tight_layout()
    plt.savefig(f"{OUTPUT_DIR}/token_histogram.png")
    plt.close()
    print("[CHART] token_histogram.png")


# -------------------------
# 6. Language Purity Ratio per Dataset
# -------------------------
def plot_language_purity():
    if not os.path.exists(UPLOAD_STATS_PATH):
        print("[SKIP] upload_stats_all.jsonl not found")
        return

    ds_kept = {}
    ds_filtered = {}

    with open(UPLOAD_STATS_PATH) as f:
        for line in f:
            try:
                rec = json.loads(line)
                for ds, tok in rec.get("dataset_tokens_kept", {}).items():
                    ds_kept[ds] = ds_kept.get(ds, 0) + tok
                for ds, tok in rec.get("dataset_tokens_filtered", {}).items():
                    ds_filtered[ds] = ds_filtered.get(ds, 0) + tok
            except Exception:
                continue

    datasets, purity = [], []
    for ds in sorted(ds_kept.keys()):
        kept = ds_kept[ds]
        filtered = ds_filtered.get(ds, 0)
        total = kept + filtered
        if total > 0:
            datasets.append(ds)
            purity.append(kept / total * 100)

    if not datasets:
        print("[SKIP] no data in upload_stats_all")
        return

    x = range(len(datasets))
    plt.figure(figsize=(12, 5))
    plt.bar(x, purity)
    plt.xticks(x, datasets, rotation=30, ha="right")
    plt.ylim(0, 100)
    plt.axhline(y=95, color="r", linestyle="--", label="95% threshold")
    plt.title("Language Purity Ratio per Dataset (post upload filter)")
    plt.ylabel("Purity (%)")
    plt.legend()
    plt.tight_layout()
    plt.savefig(f"{OUTPUT_DIR}/language_purity.png")
    plt.close()
    print("[CHART] language_purity.png")


# -------------------------
# 7. Deduplication Impact by Source
# -------------------------
def plot_dedup_impact():
    if not os.path.exists(STAGE2_REPORT):
        print("[SKIP] stage2_report.jsonl not found")
        return

    datasets, exact_dups, near_dups = [], [], []

    with open(STAGE2_REPORT) as f:
        for line in f:
            try:
                rec = json.loads(line)
                ds = list(rec.get("dataset_tokens", {}).keys())
                if not ds:
                    continue
                name = ds[0]
                summary = rec.get("summary", {})
                datasets.append(name)
                exact_dups.append(summary.get("exact_dup", 0))
                near_dups.append(summary.get("near_dup", 0))
            except Exception:
                continue

    x = range(len(datasets))
    plt.figure(figsize=(12, 5))
    plt.bar(x, exact_dups, label="exact_dup")
    plt.bar(x, near_dups, bottom=exact_dups, label="near_dup")
    plt.xticks(x, datasets, rotation=30, ha="right")
    plt.legend()
    plt.title("Deduplication Impact by Source")
    plt.ylabel("Removed documents")
    plt.tight_layout()
    plt.savefig(f"{OUTPUT_DIR}/dedup_impact.png")
    plt.close()
    print("[CHART] dedup_impact.png")


# -------------------------
# 8. Cumulative Tokens by Dataset (bar, ordered by timestamp)
# -------------------------
def plot_cumulative_tokens():
    if not os.path.exists(STAGE2_REPORT):
        print("[SKIP] stage2_report.jsonl not found")
        return

    records = []
    with open(STAGE2_REPORT) as f:
        for line in f:
            try:
                rec = json.loads(line)
                for ds, tok in rec.get("dataset_tokens", {}).items():
                    records.append((rec["timestamp"], ds, tok))
            except Exception:
                continue

    records.sort(key=lambda x: x[0])

    datasets = [r[1] for r in records]
    tokens = [r[2] for r in records]
    cumulative = []
    running = 0
    for t in tokens:
        running += t
        cumulative.append(running)

    x = range(len(datasets))
    plt.figure(figsize=(12, 5))
    plt.plot(x, cumulative, marker="o")
    plt.xticks(x, datasets, rotation=30, ha="right")
    plt.title("Cumulative Tokens over Dataset Processing Order")
    plt.ylabel("Cumulative tokens")
    plt.tight_layout()
    plt.savefig(f"{OUTPUT_DIR}/cumulative_tokens.png")
    plt.close()
    print("[CHART] cumulative_tokens.png")


# -------------------------
# CSV Export (all chart stats)
# -------------------------
def export_stats_csv():
    rows = {}

    def get(ds):
        if ds not in rows:
            rows[ds] = {
                "dataset": ds,
                "domain": "",
                "stage1_processed": 0,
                "stage1_quality_removed": 0,
                "stage1_lang_removed": 0,
                "stage1_toxic_removed": 0,
                "stage2_input": 0,
                "stage2_id_dup": 0,
                "stage2_exact_dup": 0,
                "stage2_near_dup": 0,
                "stage2_audit_fail": 0,
                "stage2_final": 0,
                "stage2_tokens": 0,
                "upload_tokens_kept": 0,
                "upload_tokens_filtered": 0,
                "avg_tokens_per_doc": 0,
            }
        return rows[ds]

    # Stage 1
    if os.path.exists(STAGE1_DIR):
        for fname in sorted(os.listdir(STAGE1_DIR)):
            if not fname.endswith(".json"):
                continue
            with open(os.path.join(STAGE1_DIR, fname)) as f:
                data = json.load(f)
            ds = data["dataset"]
            r = get(ds)
            r["stage1_processed"] = data.get("processed", 0)
            r["stage1_quality_removed"] = data.get("quality", 0)
            r["stage1_lang_removed"] = data.get("lang_low", 0)
            r["stage1_toxic_removed"] = data.get("toxic", 0)

    # Stage 2
    if os.path.exists(STAGE2_REPORT):
        with open(STAGE2_REPORT) as f:
            for line in f:
                try:
                    rec = json.loads(line)
                    summary = rec.get("summary", {})
                    for ds, tok in rec.get("dataset_tokens", {}).items():
                        r = get(ds)
                        r["stage2_input"] = summary.get("input", 0)
                        r["stage2_id_dup"] = summary.get("id_dup", 0)
                        r["stage2_exact_dup"] = summary.get("exact_dup", 0)
                        r["stage2_near_dup"] = summary.get("near_dup", 0)
                        r["stage2_audit_fail"] = summary.get("audit_fail", 0)
                        r["stage2_final"] = summary.get("final", 0)
                        r["stage2_tokens"] = tok
                        if r["stage2_final"] > 0:
                            r["avg_tokens_per_doc"] = round(tok / r["stage2_final"], 1)
                    for domain in rec.get("domain_tokens", {}).keys():
                        for ds in rec.get("dataset_tokens", {}).keys():
                            rows[ds]["domain"] = domain
                except Exception:
                    continue

    # Upload stats
    if os.path.exists(UPLOAD_STATS_PATH):
        with open(UPLOAD_STATS_PATH) as f:
            for line in f:
                try:
                    rec = json.loads(line)
                    for ds, tok in rec.get("dataset_tokens_kept", {}).items():
                        get(ds)["upload_tokens_kept"] += tok
                    for ds, tok in rec.get("dataset_tokens_filtered", {}).items():
                        get(ds)["upload_tokens_filtered"] += tok
                except Exception:
                    continue

    if not rows:
        print("[SKIP] no data for CSV export")
        return

    out_path = os.path.join(OUTPUT_DIR, "pipeline_stats.csv")
    fieldnames = list(next(iter(rows.values())).keys())
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in sorted(rows.values(), key=lambda x: x["dataset"]):
            writer.writerow(r)
    print(f"[CSV] pipeline_stats.csv")


# -------------------------
# MAIN
# -------------------------
def main():
    print("===== CHART GENERATION =====")

    for fn in [
        export_stats_csv,
        plot_dataset_tokens,
        plot_stage1_dataset,
        plot_filter_breakdown,
        plot_domain_tokens,
        plot_status_distribution,
        plot_token_histogram,
        plot_language_purity,
        plot_dedup_impact,
        plot_cumulative_tokens,
    ]:
        try:
            fn()
        except Exception as e:
            print(f"[ERROR] {fn.__name__}: {e}")

    print(f"\n[DONE] charts saved in {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()
