import os
import io
import gzip
import json
import lzma
import tarfile
from tqdm import tqdm
from datetime import datetime, timezone, timedelta
import pyarrow.parquet as pq
import time
import zstandard

from module.core.source_manager import SourceManager
from module.core.downloader_raw import DownloadCheckpoint, IntegrityValidator


# -------------------------
# RAW LOADER
# -------------------------
def _iter_jsonl_lines(f, path):
    for line in f:
        try:
            yield json.loads(line), path
        except Exception:
            continue


def _iter_parquet_bytes(data, path):
    try:
        import pyarrow as pa
        buf = pa.BufferReader(data)
        table = pq.read_table(buf)
        for row in table.to_pylist():
            yield row, path
    except Exception:
        return


def _iter_tar_members(path):
    try:
        with tarfile.open(path, "r:*") as tar:
            for member in sorted(tar.getmembers(), key=lambda m: m.name):
                if not member.isfile():
                    continue
                name = member.name
                f = tar.extractfile(member)
                if f is None:
                    continue
                inner_path = f"{path}::{name}"
                if name.endswith(".json") or name.endswith(".jsonl"):
                    text = io.TextIOWrapper(f, encoding="utf-8")
                    yield from _iter_jsonl_lines(text, inner_path)
                elif name.endswith(".json.gz") or name.endswith(".jsonl.gz"):
                    with gzip.open(f, "rt", encoding="utf-8") as gz:
                        yield from _iter_jsonl_lines(gz, inner_path)
                elif name.endswith(".parquet"):
                    yield from _iter_parquet_bytes(f.read(), inner_path)
    except Exception:
        return


def load_raw_samples(raw_dir):

    for root, _, files in os.walk(raw_dir):
        files.sort()  # deterministic order (checkpoint 안정성)

        for fname in files:
            path = os.path.join(root, fname)

            # JSON / JSONL (plain)
            if fname.endswith(".json") or fname.endswith(".jsonl"):
                with open(path, "r", encoding="utf-8") as f:
                    yield from _iter_jsonl_lines(f, path)

            # JSON.GZ / JSONL.GZ
            elif fname.endswith(".json.gz") or fname.endswith(".jsonl.gz"):
                try:
                    with gzip.open(path, "rt", encoding="utf-8") as f:
                        yield from _iter_jsonl_lines(f, path)
                except Exception:
                    continue

            # ZST
            elif fname.endswith(".zst"):
                try:
                    dctx = zstandard.ZstdDecompressor()
                    with open(path, "rb") as fh:
                        with dctx.stream_reader(fh) as reader:
                            text = io.TextIOWrapper(reader, encoding="utf-8")
                            yield from _iter_jsonl_lines(text, path)
                except Exception:
                    continue

            # XZ
            elif fname.endswith(".json.xz") or fname.endswith(".jsonl.xz"):
                try:
                    with lzma.open(path, "rt", encoding="utf-8") as f:
                        yield from _iter_jsonl_lines(f, path)
                except Exception:
                    continue

            # TAR (plain / .gz / .bz2 / .zst)
            elif fname.endswith(".tar") or fname.endswith(".tar.gz") or \
                    fname.endswith(".tgz") or fname.endswith(".tar.bz2") or \
                    fname.endswith(".tar.zst"):
                yield from _iter_tar_members(path)

            # PARQUET
            elif fname.endswith(".parquet"):
                try:
                    table = pq.read_table(path)
                    for row in table.to_pylist():
                        yield row, path
                except Exception:
                    continue

            # ARROW
            elif fname.endswith(".arrow"):
                try:
                    import pyarrow.ipc as ipc
                    try:
                        reader = ipc.open_file(path)
                    except Exception:
                        reader = ipc.open_stream(path)
                    table = reader.read_all()
                    for row in table.to_pylist():
                        yield row, path
                except Exception:
                    continue

            # TXT (plain text — 파일 전체를 하나의 doc으로)
            elif fname.endswith(".txt"):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        text = f.read().strip()
                    if text:
                        yield {"text": text}, path
                except Exception:
                    continue


def count_total_samples(raw_dir):

    total = 0

    all_files = []
    for root, _, files in os.walk(raw_dir):
        for fname in sorted(files):
            all_files.append(os.path.join(root, fname))

    for path in tqdm(all_files, desc="  counting samples", unit="file"):
        fname = os.path.basename(path)

        # JSON / JSONL (plain)
        if fname.endswith(".json") or fname.endswith(".jsonl"):
            with open(path, "r", encoding="utf-8") as f:
                total += sum(1 for _ in f)

        # JSON.GZ / JSONL.GZ
        elif fname.endswith(".json.gz") or fname.endswith(".jsonl.gz"):
            try:
                with gzip.open(path, "rt", encoding="utf-8") as f:
                    total += sum(1 for _ in f)
            except Exception:
                continue

        # ZST
        elif fname.endswith(".zst"):
            try:
                dctx = zstandard.ZstdDecompressor()
                with open(path, "rb") as fh:
                    with dctx.stream_reader(fh) as reader:
                        text = io.TextIOWrapper(reader, encoding="utf-8")
                        total += sum(1 for _ in text)
            except Exception:
                continue

        # XZ — 전체 압축 해제 없이는 카운팅 불가, 스킵
        elif fname.endswith(".json.xz") or fname.endswith(".jsonl.xz"):
            pass

        # TAR (plain / .gz / .bz2 / .zst)
        elif fname.endswith(".tar") or fname.endswith(".tar.gz") or \
                fname.endswith(".tgz") or fname.endswith(".tar.bz2") or \
                fname.endswith(".tar.zst"):
            try:
                with tarfile.open(path, "r:*") as tar:
                    for member in tar.getmembers():
                        if not member.isfile():
                            continue
                        name = member.name
                        f = tar.extractfile(member)
                        if f is None:
                            continue
                        if name.endswith(".json") or name.endswith(".jsonl"):
                            text = io.TextIOWrapper(f, encoding="utf-8")
                            total += sum(1 for _ in text)
                        elif name.endswith(".json.gz") or name.endswith(".jsonl.gz"):
                            with gzip.open(f, "rt", encoding="utf-8") as gz:
                                total += sum(1 for _ in gz)
                        elif name.endswith(".parquet"):
                            try:
                                import pyarrow as pa
                                buf = pa.BufferReader(f.read())
                                pf = pq.ParquetFile(buf)
                                total += pf.metadata.num_rows
                            except Exception:
                                continue
            except Exception:
                continue

        # PARQUET
        elif fname.endswith(".parquet"):
            try:
                pf = pq.ParquetFile(path)
                total += pf.metadata.num_rows
            except Exception:
                continue

        # ARROW
        elif fname.endswith(".arrow"):
            try:
                import pyarrow.ipc as ipc
                try:
                    reader = ipc.open_file(path)
                except Exception:
                    reader = ipc.open_stream(path)
                total += reader.read_all().num_rows
            except Exception:
                continue

        # TXT
        elif fname.endswith(".txt"):
            total += 1

    return total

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
        "processing_version": "v2"
    }

    with open(meta_out_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(meta, ensure_ascii=False) + "\n")
# -------------------------
# MAIN
# -------------------------
def run_normalizer(quota, only_dataset=None):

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
        if only_dataset is not None and name != only_dataset:
            continue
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

        if "total_samples" not in raw_meta or raw_meta["total_samples"] == 0:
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

        if total_len > 0 and start_idx >= total_len - 1:
            print(f"[SKIP] {name} (already at end, marking done)")
            checkpoint.save(name, start_idx, status="done")
            continue

        if checkpoint.exists(name):
            print(f"[RESUME] {name} from index {start_idx}")
        else:
            print(f"[START] {name}")

        if os.path.exists(output_path):
            with open(output_path, "r", encoding="utf-8") as f:
                doc_id = sum(1 for _ in f)
            mode = "a"
        else:
            doc_id = 0
            mode = "w"

        meta_out_path = os.path.join(META_DIR, f"{safe_name}.jsonl")

        # -------------------------
        # 🔥 stats (핵심 추가)
        # -------------------------
        prev_stats = load_accumulated_stats(meta_out_path) if start_idx > 0 else None
        stats = prev_stats if prev_stats else {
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
                reached_end = (i >= total_len - 2)
                if reached_end:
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