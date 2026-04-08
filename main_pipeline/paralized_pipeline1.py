# paralized_pipeline1.py

import os
import json
import time
import multiprocessing as mp
from queue import Empty
import yaml
import hashlib
from tqdm import tqdm

from datetime import datetime, timezone, timedelta
from utils.text_utils import normalize_text
from module.core.language_filter import LanguageFilter
from module.core.quality_filter import QualityFilter
from module.core.toxicity_filter import ToxicFilter
from module.core.Savepoint1 import Savepoint
from module.core.resourcemonitor import ResourceMonitor
from module.stage2.tokenizer_counter import TokenCounter

NUM_WORKERS = 50
QUEUE_SIZE = 1000

OUTPUT_DIR = "data/middle/"
os.makedirs(OUTPUT_DIR, exist_ok=True)


FALLBACK_RATIO = 3.0  # 토크나이저 실패 시 기본값


def count_lines(path):
    with open(path, "r", encoding="utf-8") as f:
        return sum(1 for _ in f)


def calibrate_ratio(data_path, sample_size=500):
    """샘플링 후 실제 토크나이즈로 chars/tokens 비율 계산"""
    try:
        tc = TokenCounter("tokenizer/keural_tokenizer.model")
    except Exception as e:
        print(f"[WARN] Tokenizer load failed: {e} → fallback ratio {FALLBACK_RATIO}")
        return FALLBACK_RATIO

    total_chars = 0
    total_tokens = 0
    sampled = 0

    with open(data_path, "r", encoding="utf-8") as f:
        for line in f:
            if sampled >= sample_size:
                break
            try:
                doc = json.loads(line)
                text = doc.get("text", "")
                if not text:
                    continue
                tokens = tc.count(text)
                if tokens == 0:
                    continue
                total_chars += len(text)
                total_tokens += tokens
                sampled += 1
            except Exception:
                continue

    if total_tokens == 0:
        print(f"[WARN] Calibration failed (0 tokens sampled) → fallback ratio {FALLBACK_RATIO}")
        return FALLBACK_RATIO

    ratio = total_chars / total_tokens
    print(f"[CALIBRATE] {sampled}개 샘플 → chars/token ratio = {ratio:.3f}")
    return ratio


def load_jsonl_stream(path):
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as e:
                print(f"[WARN] load_jsonl_stream: skipping corrupted line {lineno} in {path}: {e}")
                continue


def load_config():

    with open("config/pipeline_config.yaml") as f:
        pipeline_cfg = yaml.safe_load(f)

    with open("config/datasets.yaml") as f:
        dataset_cfg = yaml.safe_load(f)

    return pipeline_cfg, dataset_cfg


class Stage1Reporter:

    def __init__(self, path):
        self.path = path
        os.makedirs(path, exist_ok=True)

    def write(self, stats, dataset_name):

        report = {
            "dataset": dataset_name,
            "timestamp": datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S"),
            "processed": stats["processed"],
            "non_text": stats["non_text"],
            "norm_fail": stats["norm_fail"],
            "quality": stats["quality"],
            "lang_low": stats["lang_low"],
            "toxic": stats["toxic"]
        }

        safe_name = dataset_name.replace("/", "_")
        out_path = os.path.join(self.path, f"{safe_name}.json")

        with open(out_path, "w") as f:
            json.dump(report, f, indent=2)

        print("\n=== STAGE1 REPORT ===")
        for k, v in report.items():
            print(f"{k}: {v}")
        print("====================\n")


def worker(worker_id, queue, result_queue, cfg, dataset_name, domain, ratio):
    meta_dir = os.path.join("data", "metadata", "pipeline1")
    os.makedirs(meta_dir, exist_ok=True)

    meta_path = os.path.join(meta_dir, f"worker_{worker_id}.jsonl")
    meta_f = open(meta_path, "a", encoding="utf-8")
    
    lang_filter = LanguageFilter("lid.176.bin")
    quality_filter = QualityFilter(
        cfg["quality_filter"]["min_chars"],
        cfg["quality_filter"]["max_chars"]
    )
    toxic_filter = ToxicFilter()

    dataset_dir = os.path.join(OUTPUT_DIR, domain, dataset_name)
    os.makedirs(dataset_dir, exist_ok=True)
    out_path = os.path.join(dataset_dir, f"worker_{worker_id}.jsonl")

    with open(out_path, "a", encoding="utf-8") as f:
        while True:
            item = queue.get()
            if item is None:
                break

            i, sample = item
            raw_text = sample.get("text")

            if raw_text is None:
                result_queue.put({"non_text": 1})

                meta_f.write(json.dumps({
                    "dataset": dataset_name,
                    "status": "non_text",
                    "index": i
                }) + "\n")
                continue

            text = normalize_text(raw_text)
            if text is None:
                result_queue.put({"norm_fail": 1})

                meta_f.write(json.dumps({
                    "dataset": dataset_name,
                    "status": "norm_fail",
                    "index": i
                }) + "\n")
                continue

            if not quality_filter.keep(text):
                result_queue.put({"quality": 1})

                meta_f.write(json.dumps({
                    "dataset": dataset_name,
                    "status": "quality_fail",
                    "index": i
                }) + "\n")
                continue

            if domain != "code":
                lang, conf = lang_filter.detect_language(text)
                if lang not in ['ko', 'en'] or conf < 0.75:
                    result_queue.put({"lang_low": 1})

                    meta_f.write(json.dumps({
                        "dataset": dataset_name,
                        "status": "lang_low",
                        "lang": lang,
                        "confidence": conf,
                        "index": i
                    }) + "\n")
                    continue
            
            is_toxic_flag, _ = toxic_filter.toxicity_filter(text)
                
            if domain != "code" and is_toxic_flag:
                result_queue.put({"toxic": 1})
   
                meta_f.write(json.dumps({
                    "dataset": dataset_name,
                    "status": "toxic",
                    "index": i
                }) + "\n")
                continue

            doc_id = hashlib.md5(text.encode("utf-8")).hexdigest()
            doc = {
                "dataset": dataset_name,
                "id": doc_id,
                "domain":domain,
                "text": text,
                "timestamp": datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S")
            }

            f.write(json.dumps(doc) + "\n")

            meta_f.write(json.dumps({
                "dataset": dataset_name,
                "status": "passed",
                "doc_id": doc_id,
                "index": i
            }) + "\n")
            if i % 10000 == 0:
                meta_f.flush()

            tokens_est = int(len(text) / ratio)

            result_queue.put({
                "processed": 1,
                "tokens_est": tokens_est
            })


        meta_f.close()
        result_queue.put({"_done": 1})


def run_stage1(data_path, dataset_name, domain, start_index, stats, savepoint, total, target_tokens):
    if "tokens_est" not in stats:
        stats["tokens_est"] = 0

    cfg, _ = load_config()

    reporter = Stage1Reporter("evidence/reports/stage1_reports/")
    resource_monitor = ResourceMonitor()

    ratio = calibrate_ratio(data_path)

    dataset = load_jsonl_stream(data_path)

    queue = mp.Queue(maxsize=QUEUE_SIZE)
    result_queue = mp.Queue()

    workers = []
    for wid in range(NUM_WORKERS):
        p = mp.Process(
            target=worker,
            args=(wid, queue, result_queue, cfg, dataset_name, domain, ratio)
        )
        p.start()
        workers.append(p)

    last_saved = start_index - 1

    start_time = time.time()

    end_idx = 0

    i = -1
    for i, sample in enumerate(tqdm(dataset, total=total, desc=dataset_name)):
        if i < start_index:
            continue

        queue.put((i, sample))

        try:
            for _ in range(50):
                res = result_queue.get_nowait()
                for k, v in res.items():
                    if k not in ("ack",):
                        stats[k] += v
        except Empty:
            pass

        if stats["tokens_est"] + 10000 >= target_tokens:
            print(f"[STOP] {dataset_name} reached target tokens: {stats['tokens_est']:,}")
            break

        if i % 10000 == 0:
            savepoint.save(dataset_name, {
                "index": i,
                "stats": stats
            })

            last_saved = i

            reporter.write(stats, dataset_name)

            resource_monitor.log(prefix=f"STAGE1-{dataset_name}")

            elapsed = time.time() - start_time
            speed = stats["processed"] / elapsed if elapsed > 0 else 0

            progress = (i / total) * 100 if total > 0 else 0

            print(
                f"[{dataset_name}] progress={progress:.2f}% "
                f"saved={i} speed={speed:.2f} docs/sec"
            )

            KST = timezone(timedelta(hours=9))

            elapsed = time.time() - start_time

            tokens = stats["tokens_est"]
            target = target_tokens

            progress = (tokens / target) * 100 if target > 0 else 0
            token_speed = tokens / elapsed if elapsed > 0 else 0

            remaining = max(target - tokens, 0)
            eta_sec = remaining / token_speed if token_speed > 0 else 0

            # 🔥 한국시간 현재 시각
            now_kst = datetime.now(KST)

            # 🔥 예상 종료 시각 (KST)
            eta_finish = now_kst + timedelta(seconds=eta_sec)

            print(
                f"[{dataset_name}] "
                f"{progress:.2f}% | "
                f"{tokens:,}/{target:,} tokens | "
                f"{token_speed:,.0f} tok/sec | "
                f"ETA {eta_sec/3600:.2f}h | "
                f"Finish {eta_finish.strftime('%Y-%m-%d %H:%M:%S')} (KST)"
            )
        end_idx = i

    for _ in workers:
        queue.put(None)

    done = 0

    while done < len(workers):
        try:
            res = result_queue.get(timeout=0.5)

            if "_done" in res:
                done += 1
            else:
                for k, v in res.items():
                    stats[k] += v

        except Empty:
            pass

    for p in workers:
        p.join()

    savepoint.save(dataset_name, {
        "index": end_idx,
        "status": "done",
        "stats": stats
    })

    reporter.write(stats, dataset_name)

    print(f"Stage1 Done: {dataset_name} | final index={i}")


def main(quota, only_dataset=None):

    pipeline_cfg, dataset_cfg = load_config()

    savepoint = Savepoint()

    for name, source in dataset_cfg["datasets"].items():
        if only_dataset is not None and name != only_dataset:
            continue
        
        print(f"\n===== STAGE1 START: {name} =====")

        domain = source["domain"]
        target_tokens = source["target_tokens"]

        if quota.is_full(domain):
            print(f"[SKIP] {name} (domain {domain} full)")
            continue

        safe_name = name.replace("/", "_")
        data_path = f"data/normalized/{safe_name}.jsonl"

        if not os.path.exists(data_path):
            print(f"[SKIP] no file: {data_path}")
            continue

        total = count_lines(data_path)

        state = savepoint.load(name)

        if state and state.get("status") == "done":
            print(f"[SKIP] {name} (already done)")
            continue

        if state:
            print(f"[RESUME] {name} from index {state['index']}")
        else:
            print(f"[START] {name}")

        start_index = state["index"] if state else 0

        stats = state["stats"] if state else {
            "processed": 0,
            "non_text": 0,
            "norm_fail": 0,
            "quality": 0,
            "lang_low": 0,
            "toxic": 0,
            "tokens_est": 0
        }

        run_stage1(
            data_path=data_path,
            dataset_name=name,
            domain=domain,
            start_index=start_index,
            stats=stats,
            savepoint=savepoint,
            total=total,
            target_tokens=target_tokens
        )

    print("END")


if __name__ == "__main__":
    main(quota=None)