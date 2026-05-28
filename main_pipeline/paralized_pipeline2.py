import os
import glob
import psutil
import json
import multiprocessing as mp
from queue import Empty
import threading
from datetime import datetime, timezone, timedelta
import time
from tqdm import tqdm

from module.stage2.router import Router
from module.stage2.writer import Writer
from module.stage2.bucket_worker import BucketWorker
from module.stage2.checkpoint_stage2 import Stage2Checkpoint

from module.stage2.deduplicator import Deduplicator
from module.stage2.auditor import Auditor
from module.stage2.quota_controller import QuotaController
from module.stage2.tokenizer_counter import TokenCounter


INPUT_DIR = "data/middle"
BUCKET_DIR = "data/stage2/buckets"
SHARD_DIR = "data/stage2/shards2"

NUM_WORKERS = 17
NUM_BUCKETS = 16
QUEUE_SIZE = 1000

def count_lines(path):
    with open(path, "r", encoding="utf-8") as f:
        return sum(1 for _ in f)

class Stage2Reporter:

    def __init__(self, path):
        os.makedirs(path, exist_ok=True)
        self.path = os.path.join(path, "stage2_report.jsonl")

    def append(self, stats, domain_tokens, dataset_tokens):

        report = {
            "timestamp": datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S"),
            "summary": stats,
            "domain_tokens": domain_tokens,
            "dataset_tokens": dataset_tokens
        }

        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(report, ensure_ascii=False) + "\n")


def collect_input_files(only_dataset=None):
    files = glob.glob(os.path.join(INPUT_DIR, "**/*.jsonl"), recursive=True)
    if only_dataset is not None:
        files = [f for f in files if f"/{only_dataset}/" in f]
    return files


def load_targets():
    import yaml
    with open("config/pipeline_config.yaml") as f:
        return yaml.safe_load(f)["domains"]


def save_dataset_meta(res):
    meta_dir = "data/metadata"
    os.makedirs(meta_dir, exist_ok=True)

    out_path = os.path.join(meta_dir, "dataset_meta.jsonl")

    dataset_tokens = res["dataset_tokens"]

    for dataset, tokens in dataset_tokens.items():

        record = {
            "dataset": dataset,
            "total_tokens": tokens,
            "timestamp": datetime.now(timezone(timedelta(hours=9))).isoformat(),
            "processing_version": "stage2_v1"
        }

        with open(out_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def save_audit_report(res):
    audit_dir = "evidence/reports/audit"
    os.makedirs(audit_dir, exist_ok=True)

    stats = res["stats"]

    total_input = stats["input"]
    final_docs = stats["final"]

    removal = total_input - final_docs
    removal_ratio = removal / total_input if total_input > 0 else 0

    report = {
        "timestamp": datetime.now(timezone(timedelta(hours=9))).isoformat(),
        "total_input": total_input,
        "final_docs": final_docs,
        "removed_docs": removal,
        "removal_ratio": removal_ratio
    }

    out_path = os.path.join(audit_dir, "dataset_audit.json")

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

KST = timezone(timedelta(hours=9))

def monitor_progress(total_buckets, progress_file, start_time):

    while True:
        try:
            with open(progress_file, "r") as f:
                done = len(f.readlines())
        except:
            done = 0

        progress = (done / total_buckets) * 100

        elapsed = time.time() - start_time
        rate = done / elapsed if elapsed > 0 else 0

        # KST 시간
        now = datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")

        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory().percent
        print(
            f"[{now}][STAGE2] "
            f"{progress:.2f}% ({done}/{total_buckets}) | "
            f"{rate:.2f} buckets/sec | "
            f"CPU={cpu:.1f}% MEM={mem:.1f}%"
        )

        if done >= total_buckets:
            break

        time.sleep(5)
# =========================
# Routing Stage
# =========================
def run_routing(files, ckpt):

    CLEARING_FLAG = os.path.join(BUCKET_DIR, "clearing_done.flag")

    if os.path.exists(CLEARING_FLAG):
        print("[SKIP] Bucket clearing already done — resuming routing")
    else:
        # 버킷 초기화
        if os.path.exists(BUCKET_DIR):
            for f in os.listdir(BUCKET_DIR):
                if f.startswith("bucket_") and f.endswith(".jsonl"):
                    os.remove(os.path.join(BUCKET_DIR, f))
        open(CLEARING_FLAG, "w").close()

    router = Router(BUCKET_DIR, num_buckets=NUM_BUCKETS, mode="id")
    writer = Writer()

    print("\n[STEP1] Routing (id-based partition)")
    # print("[WARNING] Routing is a fast operation. Do NOT interrupt — a mid-run crash will require full re-routing from scratch.")
    print("[INFO] Progress bar updates per file, not per document. It may appear frozen at first — this is normal.\n")

    for file_path in tqdm(files, desc="  Routing files"):

        last_line = ckpt.get(file_path)
        total_lines = count_lines(file_path)

        with open(file_path, "r", encoding="utf-8") as f:

            for i, line in enumerate(tqdm(f, desc=f"  {os.path.basename(file_path)}", total=total_lines, initial=last_line, leave=False)):

                if i < last_line:
                    continue

                try:
                    doc = json.loads(line)
                except:
                    continue

                doc_id = doc.get("id") or doc.get("doc_id")
                if doc_id is None:
                    continue

                # id 기반 bucket routing
                router.route_doc(doc, writer)

                if i % 100 == 0:
                    ckpt.save(file_path, i)

    writer.close_all()


# =========================
# 2️⃣ Bucket Worker
# =========================
def process_bucket(args):
    try:
        meta_dir = "data/metadata"
        os.makedirs(meta_dir, exist_ok=True)

        meta_path = os.path.join(meta_dir, f"document_meta_{os.getpid()}.jsonl")
        meta_f = open(meta_path, "a", encoding="utf-8")
    except Exception as e:
        print(f"[ERROR] process_bucket meta init failed: {e} | args={args}", flush=True)
        return None

    bucket_path, shard_dir, start_line, total_lines, bucket_idx = args
    delay = bucket_idx * 15
    if delay > 0:
        print(f"[WAIT] {os.path.basename(bucket_path)} — {delay}초 대기 후 시작", flush=True)
        time.sleep(delay)

    bname = os.path.basename(bucket_path)
    ckpt_dir = "checkpoint/stage2_checkpoint"
    os.makedirs(ckpt_dir, exist_ok=True)
    ckpt_path = os.path.join(ckpt_dir, bname + ".ckpt")

    try:
        dedup = Deduplicator()
    except Exception as e:
        print(f"[ERROR] {bname} — Deduplicator init failed: {e}", flush=True)
        return None

    print(f"[STEP] {bname} — loading tokenizer", flush=True)
    try:
        auditor = Auditor()
        tokenizer_path = f"tokenizer/keural_tokenizer_{bucket_idx}.model"
        token_counter = TokenCounter(tokenizer_path)
    except Exception as e:
        print(f"[ERROR] {bname} — init failed: {e}", flush=True)
        return None
    print(f"[STEP] {bname} — init done, starting loop", flush=True)

    seen_ids = set()

    # domain별 writer 관리
    writers = {}

    # shard index
    shard_counts = {}

    MAX_DOCS_PER_SHARD = 5000000

    def get_writer(domain):
        if domain not in writers:
            writers[domain] = []

        if domain not in shard_counts:
            shard_counts[domain] = 0

        # 새 shard 필요하면 생성
        if (
            len(writers[domain]) == 0 or
            shard_counts[domain] >= MAX_DOCS_PER_SHARD
        ):
            shard_idx = len(writers[domain])

            domain_dir = os.path.join(shard_dir, domain)
            os.makedirs(domain_dir, exist_ok=True)

            bucket_id = os.path.basename(bucket_path).replace("bucket_", "").replace(".jsonl", "")
            shard_path = os.path.join(
                domain_dir,
                f"shard_{bucket_id}_{shard_idx}.jsonl"
            )

            f = open(shard_path, "a", encoding="utf-8")
            writers[domain].append(f)
            shard_counts[domain] = 0

        return writers[domain][-1]

    # .ckpt에서 누적 stats/tokens 로드
    local_domain_tokens = {}
    local_dataset_tokens = {}
    stats = {
        "input": 0,
        "id_dup": 0,
        "exact_dup": 0,
        "near_dup": 0,
        "audit_fail": 0,
        "final": 0
    }
    if os.path.exists(ckpt_path):
        try:
            with open(ckpt_path, "r") as _f:
                ckpt_data = json.load(_f)
                if isinstance(ckpt_data, dict) and "stats" in ckpt_data:
                    stats = ckpt_data.get("stats", stats)
                    local_domain_tokens = ckpt_data.get("domain_tokens", {})
                    local_dataset_tokens = ckpt_data.get("dataset_tokens", {})
        except:
            pass

    with open(bucket_path, "r", encoding="utf-8") as f_in:

        if start_line > 0:
            print(f"[RESUME] {os.path.basename(bucket_path)} — skipping to line {start_line} / {total_lines}")
        for line_idx, line in enumerate(tqdm(f_in, desc=f"  Bucket {os.path.basename(bucket_path)}", unit="doc", total=total_lines, mininterval=2)):

            if line_idx < start_line:
                continue

            if line_idx % 1000 == 0 and line_idx > 0:
                tmp = ckpt_path + ".tmp"
                with open(tmp, "w") as _f:
                    json.dump({
                        "offset": line_idx,
                        "stats": stats,
                        "domain_tokens": local_domain_tokens,
                        "dataset_tokens": local_dataset_tokens
                    }, _f)
                os.replace(tmp, ckpt_path)

            try:
                doc = json.loads(line)
            except:
                continue

            dataset = doc.get("dataset", "unknown")
            doc_id = doc.get("id") or doc.get("doc_id")
            text = doc.get("text")
            domain = doc.get("domain", "unknown")
            source = doc.get("dataset", "unknown")

            base_meta = {
                "doc_id": doc_id,
                "dataset": dataset,
                "source": source,
                "domain": domain,
                "timestamp": datetime.now(timezone(timedelta(hours=9))).isoformat(),
                "processing_version": "stage2_v1"
            }

            if not doc_id or not text:
                continue

            stats["input"] += 1
            # =========================
            # 1. ID dedup
            # =========================
            if doc_id in seen_ids:
                stats["id_dup"] += 1

                m = base_meta.copy()
                m["status"] = "id_dup"

                meta_f.write(json.dumps(m) + "\n")
                continue
            seen_ids.add(doc_id)

            # =========================
            # 2. Near dedup
            # =========================
            if dedup.is_exact_duplicate(text):
                stats["exact_dup"] += 1

                m = base_meta.copy()
                m["status"] = "exact_dup"

                meta_f.write(json.dumps(m) + "\n")
                continue

            if dedup.is_near_duplicate(text, doc_id):
                stats["near_dup"] += 1

                m = base_meta.copy()
                m["status"] = "near_dup"

                meta_f.write(json.dumps(m) + "\n")
                continue

            # =========================
            # 3. Token + Audit
            # =========================
            tokens = token_counter.count(text)

            meta = base_meta.copy()
            meta.update({
                "char_count": len(text),
                "token_count": tokens
            })

            doc["tokens_count"] = tokens
            doc["char_count"] = len(text)

            if not auditor.validate_document(doc):
                stats["audit_fail"] += 1

                meta["status"] = "audit_fail"

                meta_f.write(json.dumps(meta) + "\n")
                continue

            local_dataset_tokens[dataset] = (
                local_dataset_tokens.get(dataset, 0) + tokens
            )

            stats["final"] += 1

            meta["status"] = "final"

            meta_f.write(json.dumps(meta) + "\n")
            if stats["input"] % 1000 == 0:
                meta_f.flush()
            # =========================
            # 4. Quota stats
            # =========================
            local_domain_tokens[domain] = (
                local_domain_tokens.get(domain, 0) + tokens
            )

            # =========================
            # 5. domain 기준 write
            # =========================
            f = get_writer(domain)
            f.write(json.dumps(doc, ensure_ascii=False) + "\n")

            shard_counts[domain] += 1

    # close all
    for domain_files in writers.values():
        for f in domain_files:
            try:
                f.close()
            except:
                pass

    meta_f.close()

    # 완료 표시 — 재시작 시 이 버킷 스킵하고 stats만 로드
    tmp = ckpt_path + ".tmp"
    with open(tmp, "w") as _f:
        json.dump({
            "done": True,
            "stats": stats,
            "domain_tokens": local_domain_tokens,
            "dataset_tokens": local_dataset_tokens
        }, _f)
    os.replace(tmp, ckpt_path)

    with open("stage2_progress.txt", "a") as p:
        p.write("1\n")

    return {
        "domain_tokens": local_domain_tokens,
        "dataset_tokens": local_dataset_tokens,
        "stats": stats
    }

# =========================
# 3️ Bucket Parallel Stage
# =========================
def run_bucket_stage():

    print("\n[STEP2] Bucket Parallel Processing\n")
    progress_file = "stage2_progress.txt"

    # 초기화 
    with open(progress_file, "w") as p:
        pass

    total_domain_tokens = {}
    total_dataset_tokens = {}
    total_stats = {
        "input": 0,
        "id_dup": 0,
        "exact_dup": 0,
        "near_dup": 0,
        "audit_fail": 0,
        "final": 0
    }

    os.makedirs(SHARD_DIR, exist_ok=True)

    bucket_worker = BucketWorker(BUCKET_DIR)
    bucket_files = bucket_worker.list_buckets()
    
    if not bucket_files:
        print("[SKIP] No buckets")
        return {}

    total_buckets = len(bucket_files)
    start_time = time.time()
    # progress 파일 초기화
    with open(progress_file, "w") as p:
        pass

    # monitor thread 시작
    t = threading.Thread(
        target=monitor_progress,
        args=(total_buckets, progress_file, start_time),
        daemon=True
    )
    t.start()

    pool = mp.Pool(NUM_WORKERS)

    results = []

    def _read_ckpt(path):
        ckpt_file = os.path.join("checkpoint/stage2_checkpoint", os.path.basename(path) + ".ckpt")
        if os.path.exists(ckpt_file):
            try:
                with open(ckpt_file, "r") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
                    return {"offset": int(data)}  # 구버전 포맷 호환
            except:
                pass
        return {"offset": 0}

    pending = []
    skipped = 0
    for path in bucket_files:
        ckpt_data = _read_ckpt(path)
        if ckpt_data.get("done"):
            skipped += 1
            results.append({
                "domain_tokens": ckpt_data.get("domain_tokens", {}),
                "dataset_tokens": ckpt_data.get("dataset_tokens", {}),
                "stats": ckpt_data.get("stats", {
                    "input": 0, "id_dup": 0, "exact_dup": 0,
                    "near_dup": 0, "audit_fail": 0, "final": 0
                })
            })
        else:
            offset = ckpt_data.get("offset", 0)
            if offset > 0:
                print(f"[RESUME] {os.path.basename(path)} from line {offset}")
            total_lines = count_lines(path)
            pending.append((path, SHARD_DIR, offset, total_lines, len(pending)))

    if skipped > 0:
        print(f"[SKIP] {skipped} buckets already done — loading stats from checkpoint")
        with open(progress_file, "a") as p:
            p.write("1\n" * skipped)
    print(f"[PENDING] {len(pending)} buckets to process\n")

    results += pool.map(process_bucket, pending)

    pool.close()
    pool.join()

    # =========================
    # aggregate quota
    # =========================

    for res in results:
        # stats
        for k, v in res["stats"].items():
            total_stats[k] += v

        # domain
        for d, t in res["domain_tokens"].items():
            total_domain_tokens[d] = total_domain_tokens.get(d, 0) + t

        # 🔥 dataset
        for ds, t in res["dataset_tokens"].items():
            total_dataset_tokens[ds] = total_dataset_tokens.get(ds, 0) + t

    return {
        "domain_tokens": total_domain_tokens,
        "dataset_tokens": total_dataset_tokens,
        "stats": total_stats
    }
# =========================
# 4️ Quota Controller
# =========================
def run_quota(total_domain_tokens):

    print("\n[STEP3] Quota Aggregation\n")

    targets = load_targets()
    quota = QuotaController(targets)

    for domain, tokens in total_domain_tokens.items():
        quota.update(domain, tokens)

    quota.summary()

    return quota


# =========================
# MAIN
# =========================
def run_stage2(only_dataset=None):

    print("\n===== STAGE2 (BUCKET PARALLEL) START =====\n")

    os.makedirs(BUCKET_DIR, exist_ok=True)
    reporter = Stage2Reporter("evidence/reports/stage2/")


    files = collect_input_files(only_dataset)
    if not files:
        print("[SKIP] No Stage1 output")
        return

    # 새 데이터셋 시작 시 이전 bucket .ckpt 삭제 (dedup pkl은 유지)
    # 같은 데이터셋 재시작이면 .ckpt 유지 (resume)
    ckpt_dir = "checkpoint/stage2_checkpoint"
    os.makedirs(ckpt_dir, exist_ok=True)
    dataset_marker = os.path.join(ckpt_dir, "current_dataset.txt")
    prev_dataset = None
    if os.path.exists(dataset_marker):
        with open(dataset_marker, "r") as f:
            prev_dataset = f.read().strip()

    if prev_dataset != str(only_dataset):
        print(f"[STAGE2] New dataset ({only_dataset}), clearing bucket checkpoints")
        for f in os.listdir(ckpt_dir):
            if f.endswith(".ckpt"):
                os.remove(os.path.join(ckpt_dir, f))
        # 새 데이터셋이면 routing/clearing 플래그도 클리어
        for flag in ["routing_done.flag", "clearing_done.flag"]:
            flag_path = os.path.join(BUCKET_DIR, flag)
            if os.path.exists(flag_path):
                os.remove(flag_path)
        with open(dataset_marker, "w") as f:
            f.write(str(only_dataset))
    else:
        print(f"[STAGE2] Resuming dataset ({only_dataset}), keeping checkpoints")

    ckpt = Stage2Checkpoint()

    ROUTING_FLAG = os.path.join(BUCKET_DIR, "routing_done.flag")

    # 1. routing (플래그 있으면 스킵)
    if os.path.exists(ROUTING_FLAG):
        print("[SKIP] Routing already done — skipping to bucket stage")
    else:
        run_routing(files, ckpt)
        open(ROUTING_FLAG, "w").close()

    # 2. bucket parallel dedup
    res = run_bucket_stage()

    save_dataset_meta(res)
    save_audit_report(res)

    # 3. quota
    quota = run_quota(res["domain_tokens"])

    reporter.append(
        res["stats"],
        res["domain_tokens"],
        res["dataset_tokens"]
    )

    # 플래그 삭제 — 다음 라운드에서 버킷 클리어 + 라우팅 다시 수행
    CLEARING_FLAG = os.path.join(BUCKET_DIR, "clearing_done.flag")
    for flag in [ROUTING_FLAG, CLEARING_FLAG]:
        if os.path.exists(flag):
            os.remove(flag)

    print("\n===== STAGE2 COMPLETE =====\n")

    return quota


def main(only_dataset=None):
    result = run_stage2(only_dataset)
    return result


if __name__ == "__main__":
    main()