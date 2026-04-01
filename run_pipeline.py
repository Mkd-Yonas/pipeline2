import os
import yaml
import time
import sys
import subprocess
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta

from module.main_module.globalcheckpoint import GlobalCheckpoint
from module.stage2.quota_controller import QuotaController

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
def load_datasets():
    with open("config/datasets.yaml") as f:
        return yaml.safe_load(f)["datasets"]


# =========================
# Stage0: Downloader
# =========================
def run_rawdownloader():
    print("\n[Stage0] RAW Downloader START\n")

    from main_pipeline.run_rawdownloader import run_raw_downloader as hf_run
    hf_run()

    # 🔥 AI HUB 추가
    from main_pipeline.run_rawdownloader_aihub import run_aihub_downloader as aihub_run
    aihub_run()

    print("\n[Stage0] RAW Downloader DONE\n")


# =========================
# Stage0.5: Normalizer
# =========================
def run_normalizer2(quota):
    print("\n[Stage0.5] Normalizer START\n")

    from main_pipeline.run_normalizer2 import run_normalizer as hf_run
    hf_run(quota)

    # 🔥 AI HUB 추가
    from main_pipeline.run_normalizer2_aihub import run_normalizer_aihub as aihub_run
    aihub_run(quota)

    print("\n[Stage0.5] Normalizer DONE\n")


# =========================
# Stage1: Processing
# =========================
def run_stage1(quota):
    print("\n[Stage1] Processing START\n")
    import main_pipeline.paralized_pipeline1 as stage1
    stage1.main(quota)
    print("\n[Stage1] Processing DONE\n")


# =========================
# Stage2: Dedup + Shard
# =========================
def run_stage2():
    print("\n[Stage2] Dedup + Shard START\n")
    import main_pipeline.paralized_pipeline2 as stage2
    quota = stage2.main()
    print("\n[Stage2] Dedup + Shard DONE\n")
    return quota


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

    ckpt = GlobalCheckpoint()

    start_round = ckpt.get_round()
    last_stage = ckpt.get_stage()

    with open("config/pipeline_config.yaml") as f:
        targets = yaml.safe_load(f)["domains"]

    quota = QuotaController(targets)

    quota_state = ckpt.get_quota_state()
    if quota_state:
        quota.load_state(quota_state)

    MAX_ROUNDS = 1 # 본래로 돌아가기

    # =================================================
    # Stage0: RAW DOWNLOADER
    # =================================================
    with stage_logger("downloader"):
        run_rawdownloader()

    # =================================================
    # LOOP START
    # =================================================
    for round_i in range(start_round, MAX_ROUNDS):

        print(f"\n===== ROUND {round_i} =====\n")

        # =========================
        # Stage0.5: Normalizer
        # =========================
        if last_stage in [None, "downloader"]:
            with stage_logger("normalizer"):
                run_normalizer2(quota)
            ckpt.save(round_i, "normalizer")
            last_stage = "normalizer"
            run_daily_report()

        # =========================
        # Stage1
        # =========================
        if last_stage in [None, "downloader", "normalizer"]:
            with stage_logger("stage1"):
                run_stage1(quota)
            ckpt.save(round_i, "stage1")
            last_stage = "stage1"
            run_daily_report()

        # =========================
        # Stage2
        # =========================
        with stage_logger("stage2"):
            quota = run_stage2()
        ckpt.save(round_i, "stage2", quota)
        run_daily_report()

        # =========================
        # 다음 라운드 준비
        # =========================
        last_stage = None
        ckpt.save(round_i + 1, None, quota)

        if quota.is_all_full():
            print("[STOP] quota satisfied")
            break

        print("\n[PROGRESS CHECK]\n")

    run_charts()
    run_final_report()
    print("\n===== PIPELINE COMPLETE =====\n")


if __name__ == "__main__":
    main()