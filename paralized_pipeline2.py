import os
import glob
import json
import multiprocessing as mp
from queue import Empty
import threading
from datetime import datetime, timezone, timedelta
import time
from tqdm import tqdm

def count_lines(path):
    with open(path, "r", encoding="utf-8") as f:
        return sum(1 for _ in f)

from stage2.router import Router
from stage2.writer import Writer
from stage2.bucket_worker import BucketWorker
from stage2.checkpoint_stage2 import Stage2Checkpoint

from stage2.deduplicator import Deduplicator
from stage2.auditor import Auditor
from stage2.quota_controller import QuotaController
from stage2.tokenizer_counter import TokenCounter


INPUT_DIR = "data/middle"
BUCKET_DIR = "data/stage2/buckets"
SHARD_DIR = "data/stage2/shards"

NUM_WORKERS = 32
QUEUE_SIZE = 1000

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


def collect_input_files():
    return glob.glob(os.path.join(INPUT_DIR, "**/*.jsonl"), recursive=True)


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
    audit_dir = "reports/audit"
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

        print(
            f"[{now}][STAGE2] "
            f"{progress:.2f}% ({done}/{total_buckets}) | "
            f"{rate:.2f} buckets/sec"
        )

        if done >= total_buckets:
            break

        time.sleep(5)
# =========================
# Routing Stage
# =========================
def run_routing(files, ckpt):

    router = Router(BUCKET_DIR)
    writer = Writer()

    print("\n[STEP1] Routing (id-based partition)\n")

    for file_path in tqdm(files, desc="  Routing files"):

        last_line = ckpt.get(file_path)

        with open(file_path, "r", encoding="utf-8") as f:

            for i, line in enumerate(f):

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
    meta_dir = "data/metadata"
    os.makedirs(meta_dir, exist_ok=True)

    meta_path = os.path.join(meta_dir, f"document_meta_{os.getpid()}.jsonl")
    meta_f = open(meta_path, "a", encoding="utf-8")

    bucket_path, shard_dir = args

    dedup = Deduplicator()
    auditor = Auditor()
    token_counter = TokenCounter()

    seen_ids = set()

    # domain별 writer 관리
    writers = {}

    # shard index
    shard_counts = {}

    MAX_DOCS_PER_SHARD = 50000  # 조절 가능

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

            shard_path = os.path.join(
                domain_dir,
                f"shard_{shard_idx}.jsonl"
            )

            f = open(shard_path, "a", encoding="utf-8")
            writers[domain].append(f)
            shard_counts[domain] = 0

        return writers[domain][-1]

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

    with open(bucket_path, "r", encoding="utf-8") as f_in:

        total_lines = count_lines(bucket_path)
        for line in tqdm(f_in, desc=f"  Bucket {os.path.basename(bucket_path)}", unit="doc", total=total_lines, mininterval=2):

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

    # 🔥 close all
    for domain_files in writers.values():
        for f in domain_files:
            try:
                f.close()
            except:
                pass

    meta_f.close()

    with open("stage2_progress.txt", "a") as p:
        p.write("1\n")

    return {
        "domain_tokens": local_domain_tokens,
        "dataset_tokens": local_dataset_tokens,
        "stats": stats
    }

# =========================
# 3️⃣ Bucket Parallel Stage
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

    for res in pool.imap_unordered(
        process_bucket,
        [(path, SHARD_DIR) for path in bucket_files]
    ):
        results.append(res)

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
# 4️⃣ Quota Controller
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
def run_stage2():

    print("\n===== STAGE2 (BUCKET PARALLEL) START =====\n")

    os.makedirs(BUCKET_DIR, exist_ok=True)
    reporter = Stage2Reporter("reports/stage2/")


    files = collect_input_files()
    if not files:
        print("[SKIP] No Stage1 output")
        return

    ckpt = Stage2Checkpoint()

    # 1. routing
    run_routing(files, ckpt)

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

    print("\n===== STAGE2 COMPLETE =====\n")

    return quota


def main():
    result = run_stage2()
    return result


if __name__ == "__main__":
    main()