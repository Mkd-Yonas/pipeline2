import os
import json
import yaml
import time
import sys
import subprocess
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta

from module.main_module.globalcheckpoint import GlobalCheckpoint
from module.stage2.quota_controller import QuotaController
from module.core.pipeline_progress import PipelineProgress

@contextmanager
def stage_logger(stage_name):

    log_dir = os.path.join("logs", stage_name)
    os.makedirs(log_dir, exist_ok=True)

    # 🔥 KST 명시
    KST = timezone(timedelta(hours=9))
    timestamp = datetime.now(KST).strftime("%Y%m%d_%H%M%S")

    log_path = os.path.join(log_dir, f"log_{timestamp}.txt")

    original_stdout = sys.stdout
    original_stderr = sys.stderr

    with open(log_path, "w", encoding="utf-8") as f:
        sys.stdout = Tee(original_stdout, f)
        sys.stderr = Tee(original_stderr, f)
        try:
            yield
        finally:
            sys.stdout = original_stdout
            sys.stderr = original_stderr

    print(f"[LOG SAVED] {stage_name} → {log_path}")


class Tee:
    def __init__(self, *files):
        self.files = files

    def write(self, data):
        for f in self.files:
            f.write(data)
            f.flush()

    def flush(self):
        for f in self.files:
            f.flush()
# =========================
# config 로드
# =========================
def load_all_datasets():
    with open("config/datasets.yaml") as f:
        return yaml.safe_load(f)["datasets"]


# =========================
# Stage0: Downloader
# =========================
def run_rawdownloader(only_dataset=None):
    print("\n[Stage0] RAW Downloader START\n")

    from main_pipeline.run_rawdownloader import run_raw_downloader as hf_run
    hf_run(only_dataset=only_dataset)

    from main_pipeline.run_rawdownloader_aihub import run_aihub_downloader as aihub_run
    aihub_run(only_dataset=only_dataset)

    print("\n[Stage0] RAW Downloader DONE\n")


# =========================
# Stage0.5: Normalizer
# =========================
def run_normalizer2(quota, only_dataset=None):
    print("\n[Stage0.5] Normalizer START\n")

    from main_pipeline.run_normalizer2 import run_normalizer as hf_run
    hf_run(quota, only_dataset=only_dataset)

    from main_pipeline.run_normalizer2_aihub import run_normalizer_aihub as aihub_run
    aihub_run(quota, only_dataset=only_dataset)

    print("\n[Stage0.5] Normalizer DONE\n")


# =========================
# Stage1: Processing
# =========================
def run_stage1(quota, only_dataset=None):
    print("\n[Stage1] Processing START\n")
    import main_pipeline.paralized_pipeline1 as stage1
    stage1.main(quota, only_dataset=only_dataset)
    print("\n[Stage1] Processing DONE\n")


# =========================
# Stage2: Dedup + Shard
# =========================
def run_stage2(only_dataset=None):
    print("\n[Stage2] Dedup + Shard START\n")
    import main_pipeline.paralized_pipeline2 as stage2
    result = stage2.main(only_dataset=only_dataset)
    print("\n[Stage2] Dedup + Shard DONE\n")
    return result


def run_daily_report():
    subprocess.run([sys.executable, "scripts/daily_report.py", "--save"], check=False)


def run_charts():
    subprocess.run([sys.executable, "scripts/run_generate_charts.py"], check=False)


def run_final_report():
    subprocess.run([sys.executable, "scripts/final_report.py"], check=False)




# =========================
# Pipeline 실행
# =========================

def main():

    print("\n===== PIPELINE START =====\n")

    with open("config/pipeline_config.yaml") as f:
        targets = yaml.safe_load(f)["domains"]

    quota = QuotaController(targets)

    # 이전 런 quota 복원 (stage2_report.jsonl이 source of truth)
    report_path = "evidence/reports/stage2/stage2_report.jsonl"
    if os.path.exists(report_path):
        with open(report_path, "r") as f:
            for line in f:
                try:
                    rec = json.loads(line.strip())
                    for domain, tokens in rec.get("domain_tokens", {}).items():
                        quota.update(domain, tokens)
                except Exception:
                    pass
        print("[QUOTA] Restored from stage2_report.jsonl")

    # upload 후처리 필터 토큰 차감 (upload_stats_all.jsonl)
    # stage2_report는 sharding 기준 토큰이지만, 실제 업로드 시 언어 필터로 걸러진 토큰은 차감
    upload_stats_path = "upload_stats_all.jsonl"
    if os.path.exists(upload_stats_path):
        try:
            import yaml as _yaml
            with open("config/datasets.yaml") as _f:
                ds_cfg = _yaml.safe_load(_f)
            ds_domain_map = {k: v.get("domain", "unknown") for k, v in ds_cfg.get("datasets", {}).items()}

            ds_filtered = {}
            with open(upload_stats_path, "r") as f:
                for line in f:
                    try:
                        rec = json.loads(line.strip())
                        for ds, tok in rec.get("dataset_tokens_filtered", {}).items():
                            ds_filtered[ds] = ds_filtered.get(ds, 0) + tok
                    except Exception:
                        pass

            domain_filtered = {}
            for ds, tok in ds_filtered.items():
                domain = ds_domain_map.get(ds, "english")
                domain_filtered[domain] = domain_filtered.get(domain, 0) + tok

            for domain, tok in domain_filtered.items():
                if domain in quota.domain_tokens:
                    quota.domain_tokens[domain] = max(0, quota.domain_tokens[domain] - tok)
                    quota.total_tokens = max(0, quota.total_tokens - tok)

            print(f"[QUOTA] Upload-filter deducted: { {d: f'{t/1e9:.2f}B' for d, t in domain_filtered.items()} }")
        except Exception as e:
            print(f"[QUOTA] upload_stats deduction failed: {e}")

    progress = PipelineProgress()
    datasets = load_all_datasets()

    for name, source in datasets.items():
        domain = source.get("domain")

        if domain and quota.is_full(domain):
            print(f"[SKIP] {name} (domain '{domain}' quota full)")
            continue

        print(f"\n===== [{name}] START =====\n")

        # Stage0: Download
        if not progress.is_done(name, "stage0"):
            progress.mark_running(name, "stage0")
            with stage_logger("downloader"):
                run_rawdownloader(only_dataset=name)
            progress.mark_done(name, "stage0")
        else:
            print(f"[SKIP] {name} stage0 (already done)")

        # Stage0.5: Normalize
        if not progress.is_done(name, "stage05"):
            progress.mark_running(name, "stage05")
            with stage_logger("normalizer"):
                run_normalizer2(quota, only_dataset=name)
            progress.mark_done(name, "stage05")
        else:
            print(f"[SKIP] {name} stage05 (already done)")

        # Stage1: Filter
        if not progress.is_done(name, "stage1"):
            progress.mark_running(name, "stage1")
            with stage_logger("stage1"):
                run_stage1(quota, only_dataset=name)
            progress.mark_done(name, "stage1")
        else:
            print(f"[SKIP] {name} stage1 (already done)")

        # Stage2: Dedup + Shard
        if not progress.is_done(name, "stage2"):
            progress.mark_running(name, "stage2")
            with stage_logger("stage2"):
                result = run_stage2(only_dataset=name)
            if result is not None:
                for domain, tokens in result.to_dict().get("domain_tokens", {}).items():
                    quota.update(domain, tokens)
            progress.mark_done(name, "stage2")
        else:
            print(f"[SKIP] {name} stage2 (already done)")

        run_daily_report()
        print(f"\n===== [{name}] COMPLETE =====\n")

        if quota.is_all_full():
            print("[STOP] All domain quotas satisfied")
            break

    quota.summary()

    run_charts()
    run_final_report()
    print("\n===== PIPELINE COMPLETE =====\n")


if __name__ == "__main__":
    main()