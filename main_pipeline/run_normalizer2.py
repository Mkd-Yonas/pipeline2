import os
import json
from tqdm import tqdm
from datetime import datetime, timezone, timedelta
import pyarrow.parquet as pq
import time 

from module.core.source_manager import SourceManager
from module.core.downloader_raw import DownloadCheckpoint, IntegrityValidator


# -------------------------
# RAW LOADER
# -------------------------
def load_raw_samples(raw_dir):

    for root, _, files in os.walk(raw_dir):
        files.sort()  # deterministic order (checkpoint 안정성)

        for fname in files:
            path = os.path.join(root, fname)

            # JSON / JSONL
            if fname.endswith(".json") or fname.endswith(".jsonl"):
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        try:
                            sample = json.loads(line)
                            yield sample, path
                        except Exception as e:
                            continue

            # PARQUET
            elif fname.endswith(".parquet"):
                try:
                    table = pq.read_table(path)
                    for row in table.to_pylist():
                        yield row, path
                except Exception as e:
                    continue


def count_total_samples(raw_dir):

    total = 0

    for root, _, files in os.walk(raw_dir):
        files.sort()

        for fname in files:
            path = os.path.join(root, fname)

            # JSON
            if fname.endswith(".json") or fname.endswith(".jsonl"):
                with open(path, "r", encoding="utf-8") as f:
                    for _ in f:
                        total += 1

            # PARQUET
            elif fname.endswith(".parquet"):
                try:
                    pf = pq.ParquetFile(path)
                    total += pf.metadata.num_rows   # 🔥 핵심 (빠름)
                except:
                    continue

    return total

def save_metadata(meta_out_path, name, domain, raw_path, output_path, stats, start_idx, i, KST):

    meta = {
        "dataset": name,
        "domain": domain,
        "input_path": raw_path,
        "output_path": output_path,
        "stats": stats,
        "start_index": start_idx,
        "end_index": i,
        "processed_in_run": stats["total_seen"],
        "written_in_run": stats["written"],
        "timestamp": datetime.now(KST).isoformat(),
        "processing_version": "v2"
    }

    with open(meta_out_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(meta, ensure_ascii=False) + "\n")
# -------------------------
# MAIN
# -------------------------
def run_normalizer(quota):

    print("\n===== NORMALIZATION (RAW → JSONL) START (HUGGING FACE) =====\n")

    source_manager = SourceManager("config/datasets.yaml")
    sources = source_manager.list_sources()

    checkpoint = DownloadCheckpoint()
    validator = IntegrityValidator()

    RAW_META_DIR = "data/raw_meta"
    OUTPUT_DIR = "data/normalized"
    META_DIR = "data/normalized_meta"

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(META_DIR, exist_ok=True)

    KST = timezone(timedelta(hours=9))

    for name, source in sources.items():
        if source.get("type") != "hugg":
            print(f"[SKIP] AI Hub data: {name}")
            continue

        domain = source.get("domain")

        # -------------------------
        # quota
        # -------------------------
        if quota.is_full(domain):
            print(f"[SKIP] quota full: {name}")
            continue

        safe_name = name.replace("/", "_")

        # -------------------------
        # raw_meta 로드
        # -------------------------
        meta_path = os.path.join(RAW_META_DIR, f"{safe_name}.json")

        if not os.path.exists(meta_path):
            print(f"[SKIP] no meta: {name}")
            continue

        with open(meta_path, "r") as f:
            raw_meta = json.load(f)

        raw_path = raw_meta.get("download_path")

        if not raw_path or not os.path.exists(raw_path):
            print(f"[SKIP] no raw data: {name}")
            continue

        if "total_samples" not in raw_meta:
            print(f"[INFO] counting total samples: {name}")
            total_len = count_total_samples(raw_path)
            raw_meta["total_samples"] = total_len

            with open(meta_path, "w") as f:
                json.dump(raw_meta, f, indent=2)
        else:
            total_len = raw_meta["total_samples"]
        # -------------------------
        # output
        # -------------------------
        output_path = os.path.join(OUTPUT_DIR, f"{safe_name}.jsonl")

        if checkpoint.is_done(name):
            print(f"[SKIP] {name} (already done)")
            continue
        # -------------------------
        # checkpoint
        # -------------------------
        start_idx = checkpoint.get_index(name)

        if checkpoint.exists(name):
            print(f"[RESUME] {name} from index {start_idx}")
        else:
            print(f"[START] {name}")

        doc_id = start_idx
        mode = "a" if os.path.exists(output_path) else "w"

        # -------------------------
        # 🔥 stats (핵심 추가)
        # -------------------------
        stats = {
            "total_seen": 0,
            "written": 0,
            "no_text": 0,
            "empty_text": 0,
            "error": 0
        }

        processed = 0

        dataset = load_raw_samples(raw_path)

        start_time = time.time()
        pbar = tqdm(total=total_len, desc=f"Normalizing {name}")
        pbar.update(start_idx)
        meta_out_path = os.path.join(META_DIR, f"{safe_name}.jsonl")

        with open(output_path, mode, encoding="utf-8") as f_out:

            i = start_idx - 1  #  안전 초기화

            try:
                for i, (sample, file_path) in enumerate(dataset):

                    if i < start_idx:
                        continue

                    pbar.update(1)
                    stats["total_seen"] += 1

                    # -------------------------
                    # text 추출
                    # -------------------------
                    try:
                        text = sample.get(source["field"]) # if와 none 즉 ai_hub과 hugg 따로 
                    except:
                        stats["error"] += 1
                        continue

                    if text is None:
                        stats["no_text"] += 1
                        continue

                    if not isinstance(text, str) or not text.strip():
                        stats["empty_text"] += 1
                        continue

                    # -------------------------
                    # doc 생성
                    # -------------------------
                    doc = {
                        "doc_id": f"{safe_name}_{doc_id}",
                        "source_name": name,
                        "domain": domain,
                        "language": source.get("language"),
                        "text": text,
                        "url": sample.get("url"),
                        "license": source.get("license"),
                        "source_file": file_path,
                        "source_index": i,
                        "timestamp": datetime.now(KST).isoformat(),
                        "raw_path": raw_path,
                        "processing_version": "v2"
                    }

                    f_out.write(json.dumps(doc, ensure_ascii=False) + "\n")

                    doc_id += 1
                    processed += 1
                    stats["written"] += 1

                    # -------------------------
                    # checkpoint + metadata (주기 저장)
                    # -------------------------
                    if processed % 10000 == 0:
                        checkpoint.save(name, i, status="running")
                        # validator.validate(output_path, name)

                        save_metadata(
                            meta_out_path,
                            name,
                            domain,
                            raw_path,
                            output_path,
                            stats,
                            start_idx,
                            i,
                            KST
                        )

                    # -------------------------
                    # chunk 제한
                    # -------------------------
                    # if processed >= 50000:
                    #     print(f"[STOP] {name} chunk limit")
                    #     break

            finally:
                # 🔥 반드시 실행됨 (Ctrl+C 포함)
                reached_end = (i >= total_len - 1)
                hit_chunk_limit = (processed >= 50000)

                if reached_end and not hit_chunk_limit:
                    status = "done"
                else:
                    status = "partial"

                checkpoint.save(name, i, status=status)

                save_metadata(
                    meta_out_path,
                    name,
                    domain,
                    raw_path,
                    output_path,
                    stats,
                    start_idx,
                    i,
                    KST
                )

                validator.validate(output_path, name)

        print(f"[DONE] {name} → {stats['written']} docs")
        print(f"[STATS] {stats}")

    print("\n===== NORMALIZATION COMPLETE =====\n")

if __name__ == "__main__":
    run_normalizer(quota=None)