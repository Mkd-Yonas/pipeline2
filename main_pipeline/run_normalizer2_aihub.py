import os
import json
import time
from tqdm import tqdm
from datetime import datetime, timezone, timedelta
import pyarrow.parquet as pq
import yaml

from module.core.downloader_raw import DownloadCheckpoint, IntegrityValidator


# -------------------------
# CONFIG
# -------------------------
def load_config():
    with open("config/ai_hub.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)["datasets"]


# -------------------------
# YAML PATH PARSER
# 예: paragraphs[].sentences[].text
# -------------------------
def parse_path(path_expr: str):
    parts = []
    for token in path_expr.split("."):
        if token.endswith("[]"):
            parts.append((token[:-2], True))
        else:
            parts.append((token, False))
    return parts


# -------------------------
# PATH EXTRACTOR
# 항상 list 반환
# -------------------------
def extract_values_by_path(obj, path_expr: str):  # dic list 가져오기 
    tokens = parse_path(path_expr)

    def _walk(current, idx):
        if idx >= len(tokens):
            return [current]

        key, is_list = tokens[idx]

        if not isinstance(current, dict):
            return []

        if key not in current:
            return []

        value = current[key]

        if is_list:
            if not isinstance(value, list):
                return []
            out = []
            for item in value:
                out.extend(_walk(item, idx + 1))
            return out

        return _walk(value, idx + 1)

    return _walk(obj, 0)


# -------------------------
# SAMPLE ROOT EXTRACTOR
# sample_root:
#   null -> sample 자체 사용
#   "documents[]" -> documents 아래 list 각 원소를 sample로 사용
# -------------------------
def extract_sample_objects(sample, sample_root):  # dict에서 text 뭉치로 합쳐서 가져오기 
    if not sample_root:
        return [sample]

    values = extract_values_by_path(sample, sample_root)
    out = []

    for v in values:
        if isinstance(v, list):
            for item in v:
                if isinstance(item, dict):
                    out.append(item)
        elif isinstance(v, dict):
            out.append(v)

    return out


# -------------------------
# TEXT EXTRACTOR
# extraction:
#   paths:
#     - "paragraphs[].sentences[].text"
#   join_with: " "
#   dedup: false
#   strip: true
#   min_length: 1
# -------------------------
def dedup_preserve_order(items):
    seen = set()
    out = []

    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)

    return out


def extract_text_from_sample(sample, source):  # text 정제해서 가져오기 
    extraction = source.get("extraction", {})
    paths = extraction.get("paths", [])
    join_with = extraction.get("join_with", " ")
    do_dedup = extraction.get("dedup", False)
    do_strip = extraction.get("strip", True)
    min_length = extraction.get("min_length", 1)

    if not paths:
        return None

    texts = []

    for path_expr in paths:
        values = extract_values_by_path(sample, path_expr)

        for v in values:
            if isinstance(v, str):
                txt = v.strip() if do_strip else v
                if txt:
                    texts.append(txt)

    if do_dedup:
        texts = dedup_preserve_order(texts)

    if not texts:
        return None

    text = join_with.join(texts)

    if do_strip:
        text = text.strip()

    if len(text) < min_length:
        return None

    return text


# -------------------------
# RAW JSON LOADER
# .json 은 line-by-line 아님
# .jsonl 은 line-by-line
# -------------------------
def iter_json_file(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return

    if isinstance(data, dict):
        yield data, path
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                yield item, path


def iter_jsonl_file(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                    if isinstance(item, dict):
                        yield item, path
                except Exception:
                    continue
    except Exception:
        return


def iter_parquet_file(path):
    try:
        table = pq.read_table(path)
        for row in table.to_pylist():
            if isinstance(row, dict):
                yield row, path
    except Exception:
        return


# -------------------------
# RAW LOADER
# sample_root가 있으면 1 raw record -> 여러 sample object 가능
# checkpoint 안정성을 위해 deterministic order 유지
# -------------------------
def load_raw_samples(raw_dir, source):   # 전체 텍스트 말뭉치들 가져오기 
    extraction = source.get("extraction", {})
    sample_root = extraction.get("sample_root")

    for root, _, files in os.walk(raw_dir):
        files.sort()

        for fname in files:
            path = os.path.join(root, fname)

            raw_iter = None

            if fname.endswith(".jsonl"):
                raw_iter = iter_jsonl_file(path)
            elif fname.endswith(".json"):
                raw_iter = iter_json_file(path)
            elif fname.endswith(".parquet"):
                raw_iter = iter_parquet_file(path)
            else:
                continue

            for raw_obj, file_path in raw_iter:
                sample_objects = extract_sample_objects(raw_obj, sample_root)

                if not sample_objects:
                    yield None, file_path
                    continue

                for sample in sample_objects:
                    yield sample, file_path


# -------------------------
# TOTAL SAMPLE COUNT
# 실제 normalizer가 순회하는 sample 기준으로 카운트
# -------------------------
def count_total_samples(raw_dir, source):
    total = 0
    extraction = source.get("extraction", {})
    sample_root = extraction.get("sample_root")

    for root, _, files in os.walk(raw_dir):
        files.sort()

        for fname in files:
            path = os.path.join(root, fname)

            if fname.endswith(".jsonl"):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if not line:
                                continue
                            try:
                                raw_obj = json.loads(line)
                            except Exception:
                                continue

                            if not isinstance(raw_obj, dict):
                                continue

                            objs = extract_sample_objects(raw_obj, sample_root)
                            total += max(len(objs), 1)
                except Exception:
                    continue

            elif fname.endswith(".json"):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)

                    if isinstance(data, dict):
                        objs = extract_sample_objects(data, sample_root)
                        total += max(len(objs), 1)

                    elif isinstance(data, list):
                        for item in data:
                            if not isinstance(item, dict):
                                continue
                            objs = extract_sample_objects(item, sample_root)
                            total += max(len(objs), 1)
                except Exception:
                    continue

            elif fname.endswith(".parquet"):
                try:
                    table = pq.read_table(path)
                    for row in table.to_pylist():
                        if not isinstance(row, dict):
                            continue
                        objs = extract_sample_objects(row, sample_root)
                        total += max(len(objs), 1)
                except Exception:
                    continue

    return total


# -------------------------
# METADATA SAVE
# -------------------------
def load_accumulated_stats(meta_out_path):
    """이전 런의 누적 stats 로드 (resume용)"""
    if not os.path.exists(meta_out_path):
        return None
    last = None
    with open(meta_out_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                last = json.loads(line)
    return last.get("stats") if last else None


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
        "processing_version": "aihub_v1"
    }

    with open(meta_out_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(meta, ensure_ascii=False) + "\n")


# -------------------------
# MAIN
# -------------------------
def run_normalizer_aihub(quota=None):
    print("\n===== NORMALIZATION (RAW → JSONL) START AIHUB =====\n")

    sources = load_config()

    checkpoint = DownloadCheckpoint()
    validator = IntegrityValidator()

    RAW_META_DIR = "data/raw_meta"
    OUTPUT_DIR = "data/normalized"
    META_DIR = "data/normalized_meta"

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(META_DIR, exist_ok=True)

    KST = timezone(timedelta(hours=9))

    for name, source in sources.items():
        domain = source.get("domain")

        if quota is not None and hasattr(quota, "is_full"):
            if quota.is_full(domain):
                print(f"[SKIP] quota full: {name}")
                continue

        safe_name = name.replace("/", "_")

        # -------------------------
        # raw_meta load
        # -------------------------
        meta_path = os.path.join(RAW_META_DIR, f"{safe_name}.json")

        if not os.path.exists(meta_path):
            print(f"[SKIP] no meta: {name}")
            continue

        with open(meta_path, "r", encoding="utf-8") as f:
            raw_meta = json.load(f)

        raw_path = raw_meta.get("download_path")

        if not raw_path or not os.path.exists(raw_path):
            print(f"[SKIP] no raw data: {name}")
            continue

        if "total_samples" not in raw_meta:
            print(f"[INFO] counting total samples: {name}")
            total_len = count_total_samples(raw_path, source)
            raw_meta["total_samples"] = total_len

            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(raw_meta, f, indent=2, ensure_ascii=False)
        else:
            total_len = raw_meta["total_samples"]

        output_path = os.path.join(OUTPUT_DIR, f"{safe_name}.jsonl")

        if checkpoint.is_done(name):
            print(f"[SKIP] {name} (already done)")
            continue

        start_idx = checkpoint.get_index(name)

        if start_idx >= total_len - 1:
            print(f"[SKIP] {name} (already at end, marking done)")
            checkpoint.save(name, start_idx, status="done")
            continue

        if checkpoint.exists(name):
            print(f"[RESUME] {name} from index {start_idx}")
        else:
            print(f"[START] {name}")

        doc_id = start_idx
        mode = "a" if os.path.exists(output_path) else "w"

        meta_out_path = os.path.join(META_DIR, f"{safe_name}.jsonl")

        prev_stats = load_accumulated_stats(meta_out_path) if start_idx > 0 else None
        stats = prev_stats if prev_stats else {
            "total_seen": 0,
            "written": 0,
            "no_text": 0,
            "empty_text": 0,
            "extract_fail": 0,
            "error": 0
        }

        dataset = load_raw_samples(raw_path, source)

        pbar = tqdm(total=total_len, desc=f"AIHub Normalizing {name}")
        pbar.update(start_idx)
        processed = 0

        with open(output_path, mode, encoding="utf-8") as f_out:
            i = start_idx - 1

            try:
                for i, (sample, file_path) in enumerate(dataset):
                    if i < start_idx:
                        continue

                    pbar.update(1)
                    stats["total_seen"] += 1

                    if sample is None:
                        stats["extract_fail"] += 1
                        continue

                    try:
                        text = extract_text_from_sample(sample, source)
                    except Exception:
                        stats["error"] += 1
                        continue

                    if text is None:
                        stats["no_text"] += 1
                        continue

                    if not isinstance(text, str) or not text.strip():
                        stats["empty_text"] += 1
                        continue

                    doc = {
                        "doc_id": f"{safe_name}_{doc_id}",
                        "source_name": name,
                        "domain": domain,
                        "language": source.get("language"),
                        "text": text,
                        "url": sample.get("url") if isinstance(sample, dict) else None,
                        "license": source.get("license"),
                        "source_file": file_path,
                        "source_index": i,
                        "timestamp": datetime.now(KST).isoformat(),
                        "raw_path": raw_path,
                        "processing_version": "aihub_v1"
                    }

                    f_out.write(json.dumps(doc, ensure_ascii=False) + "\n")

                    doc_id += 1
                    processed += 1
                    stats["written"] += 1

                    if processed % 10000 == 0:
                        checkpoint.save(name, i, status="running")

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

            finally:
                reached_end = (i >= total_len - 2)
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
                pbar.close()

        print(f"[DONE] {name} → {stats['written']} docs")
        print(f"[STATS] {stats}")

    print("\n===== AIHUB NORMALIZATION COMPLETE =====\n")


if __name__ == "__main__":
    run_normalizer_aihub(quota=None)