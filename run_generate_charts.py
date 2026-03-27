import os
import json
from collections import defaultdict, Counter
import matplotlib.pyplot as plt
import glob


# -------------------------
# 경로 설정
# -------------------------
STAGE1_DIR = "evidence/reports/stage1_reports"
STAGE2_META = "evidence/reports/stage2/stage2_report.jsonl"
OUTPUT_DIR = "evidence/charts"

os.makedirs(OUTPUT_DIR, exist_ok=True)



META_DIR = "data/metadata"
OUTPUT_DIR = "evidence/charts"

DATASET_META = "data/metadata/dataset_meta.jsonl"
def plot_dataset_tokens():
    dataset_tokens = {}

    with open(DATASET_META) as f:
        for line in f:
            data = json.loads(line)

            dataset = data["dataset"]
            tokens = data["total_tokens"]

            dataset_tokens[dataset] = tokens

    labels = list(dataset_tokens.keys())
    values = list(dataset_tokens.values())

    plt.figure()
    plt.bar(labels, values)
    plt.xticks(rotation=30)
    plt.title("Tokens per Dataset")
    plt.tight_layout()

    plt.savefig(f"{OUTPUT_DIR}/dataset_tokens.png")
    plt.close()

# -------------------------
# 1. Stage1 Dataset Bar
# -------------------------
def plot_stage1_dataset():
    datasets = []
    processed = []
    filtered = []

    for file in os.listdir(STAGE1_DIR):
        if not file.endswith(".json"):
            continue

        path = os.path.join(STAGE1_DIR, file)

        with open(path) as f:
            data = json.load(f)

        name = data["dataset"]
        total = data["processed"]
        fail = (
            data.get("quality", 0)
            + data.get("lang_low", 0)
            + data.get("toxic", 0)
        )

        datasets.append(name)
        processed.append(total)
        filtered.append(fail)

    x = range(len(datasets))

    plt.figure()
    plt.bar(x, processed, label="processed")
    plt.bar(x, filtered, label="filtered")

    plt.xticks(x, datasets, rotation=30)
    plt.legend()
    plt.title("Dataset Processing")
    plt.tight_layout()

    plt.savefig(f"{OUTPUT_DIR}/dataset_processing.png")
    plt.close()


# -------------------------
# 2. Filter Breakdown
# -------------------------
def plot_filter_breakdown():
    total = Counter()

    for file in os.listdir(STAGE1_DIR):
        if not file.endswith(".json"):
            continue

        path = os.path.join(STAGE1_DIR, file)

        with open(path) as f:
            data = json.load(f)

        total["quality"] += data.get("quality", 0)
        total["lang_low"] += data.get("lang_low", 0)
        total["toxic"] += data.get("toxic", 0)

    labels = list(total.keys())
    values = list(total.values())

    plt.figure()
    plt.pie(values, labels=labels, autopct="%1.1f%%")
    plt.title("Filter Breakdown")

    plt.savefig(f"{OUTPUT_DIR}/filter_breakdown.png")
    plt.close()


# -------------------------
# 3. Domain Token Distribution
# -------------------------
CHECKPOINT_PATH = "checkpoint/globalcheckpoint/global_checkpoint.json"


def plot_domain_tokens():
    with open(CHECKPOINT_PATH) as f:
        data = json.load(f)

    domain_tokens = data["quota"]["domain_tokens"]

    labels = list(domain_tokens.keys())
    values = list(domain_tokens.values())

    plt.figure()
    plt.pie(values, labels=labels, autopct="%1.1f%%")
    plt.title("Domain Token Distribution")

    plt.savefig(f"{OUTPUT_DIR}/domain_tokens.png")
    plt.close()
# -------------------------
# 4. Status Distribution
# -------------------------
STAGE2_REPORT = "evidence/reports/stage2/stage2_report.jsonl"
OUTPUT_DIR = "evidence/charts"


def plot_status_distribution():
    with open(STAGE2_REPORT) as f:
        data = json.loads(f.readline())

    stats = data["summary"]

    labels = []
    values = []

    for k, v in stats.items():
        if k == "input":
            continue
        labels.append(k)
        values.append(v)

    plt.figure()
    plt.pie(values, labels=labels, autopct="%1.1f%%")
    plt.title("Stage2 Status Distribution")

    plt.savefig(f"{OUTPUT_DIR}/status_distribution.png")
    plt.close()


# -------------------------
# 5. Token per Doc Histogram
# -------------------------
# def plot_token_histogram():
#     tokens_list = []

#     with open(STAGE2_META) as f:
#         for line in f:
#             meta = json.loads(line)

#             if meta.get("status") != "final":
#                 continue

#             tokens_list.append(meta.get("tokens", 0))

#     plt.figure()
#     plt.hist(tokens_list, bins=50)
#     plt.title("Tokens per Document")

#     plt.savefig(f"{OUTPUT_DIR}/token_histogram.png")
#     plt.close()


# -------------------------
# MAIN
# -------------------------
def main():
    print("===== STAGE3: CHARTS GENERATION =====")

    plot_stage1_dataset()
    plot_filter_breakdown()
    plot_domain_tokens()
    plot_status_distribution()
    plot_dataset_tokens()

    print(f"[DONE] charts saved in {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()