import json
import os

# -----------------------------
# 경로 설정
# -----------------------------
BASE = "evidence/reports"

stage1_dir = os.path.join(BASE, "stage1_reports")
stage2_path = os.path.join(BASE, "stage2", "stage2_report.jsonl")
output_path = os.path.join(BASE, "audit", "full_audit.json")

# -----------------------------
# Stage1 읽기
# -----------------------------
files = [
    os.path.join(stage1_dir, f)
    for f in os.listdir(stage1_dir)
    if f.endswith(".json")
]

dataset_stats = []

total_input = 0
total_filter_removed = 0

for path in files:
    with open(path, "r") as fp:
        data = json.load(fp)

    dataset = data["dataset"]
    passed = data["processed"]

    removed = (
        data.get("quality", 0)
        + data.get("lang_low", 0)
        + data.get("toxic", 0)
        + data.get("norm_fail", 0)
    )

    input_n = passed + removed

    dataset_stats.append({
        "dataset": dataset,
        "input": input_n,
        "passed_filter": passed,
        "removed_filter": removed
    })

    total_input += input_n
    total_filter_removed += removed


# -----------------------------
# Stage2 읽기 (마지막 라인)
# -----------------------------
with open(stage2_path, "r") as f:
    lines = f.readlines()
    global_audit = json.loads(lines[-1])

# -----------------------------
# dedup 정확 계산
# -----------------------------
summary = global_audit["summary"]

dedup_removed = (
    summary.get("id_dup", 0)
    + summary.get("exact_dup", 0)
    + summary.get("near_dup", 0)
)

# -----------------------------
# dataset별 계산
# -----------------------------
for d in dataset_stats:
    input_n = d["input"]

    # dedup 비율 분배
    ratio = input_n / total_input if total_input > 0 else 0
    dedup_est = int(dedup_removed * ratio)

    final = d["passed_filter"] - dedup_est
    final = max(final, 0)

    d["filter_ratio"] = round(d["removed_filter"] / input_n, 4) if input_n > 0 else 0
    d["final_ratio"] = round(final / input_n, 4) if input_n > 0 else 0

    d["dedup_removed_est"] = dedup_est
    d["final"] = final


# -----------------------------
# 최종 출력
# -----------------------------
output = {
    "summary": {
        "total_input": total_input,
        "filter_removed": total_filter_removed,
        "dedup_removed": dedup_removed,
        "final_docs_est": sum(d["final"] for d in dataset_stats)
    },
    "datasets": dataset_stats
}

os.makedirs(os.path.dirname(output_path), exist_ok=True)

with open(output_path, "w") as f:
    json.dump(output, f, indent=2)

print(f"✅ full audit 생성 완료 → {output_path}")