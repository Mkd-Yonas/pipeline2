"""
Raw file loader — 모든 확장자 지원
yield: (dict, path)
"""

import gzip
import io
import json
import lzma
import os
import tarfile

import pyarrow.parquet as pq
import zstandard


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
                    yield from _iter_jsonl_lines(io.TextIOWrapper(f, "utf-8"), inner_path)
                elif name.endswith(".json.gz") or name.endswith(".jsonl.gz"):
                    with gzip.open(f, "rt", encoding="utf-8") as gz:
                        yield from _iter_jsonl_lines(gz, inner_path)
                elif name.endswith(".parquet"):
                    yield from _iter_parquet_bytes(f.read(), inner_path)
    except Exception:
        return


def iter_raw_files(raw_dir):
    """
    raw_dir 하위 모든 파일을 확장자별로 파싱해 (dict, path) yield.
    파일 순서는 deterministic (sorted).
    """
    for root, _, files in os.walk(raw_dir):
        for fname in sorted(files):
            path = os.path.join(root, fname)

            if fname.endswith(".json") or fname.endswith(".jsonl"):
                with open(path, "r", encoding="utf-8") as f:
                    yield from _iter_jsonl_lines(f, path)

            elif fname.endswith(".json.gz") or fname.endswith(".jsonl.gz"):
                try:
                    with gzip.open(path, "rt", encoding="utf-8") as f:
                        yield from _iter_jsonl_lines(f, path)
                except Exception:
                    continue

            elif fname.endswith(".zst"):
                try:
                    dctx = zstandard.ZstdDecompressor()
                    with open(path, "rb") as fh:
                        with dctx.stream_reader(fh) as reader:
                            yield from _iter_jsonl_lines(io.TextIOWrapper(reader, "utf-8"), path)
                except Exception:
                    continue

            elif fname.endswith(".json.xz") or fname.endswith(".jsonl.xz"):
                try:
                    with lzma.open(path, "rt", encoding="utf-8") as f:
                        yield from _iter_jsonl_lines(f, path)
                except Exception:
                    continue

            elif fname.endswith(".tar") or fname.endswith(".tar.gz") or \
                    fname.endswith(".tgz") or fname.endswith(".tar.bz2") or \
                    fname.endswith(".tar.zst"):
                yield from _iter_tar_members(path)

            elif fname.endswith(".parquet"):
                try:
                    table = pq.read_table(path)
                    for row in table.to_pylist():
                        yield row, path
                except Exception:
                    continue

            elif fname.endswith(".arrow"):
                try:
                    import pyarrow.ipc as ipc
                    try:
                        reader = ipc.open_file(path)
                    except Exception:
                        reader = ipc.open_stream(path)
                    for row in reader.read_all().to_pylist():
                        yield row, path
                except Exception:
                    continue

            elif fname.endswith(".txt"):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        text = f.read().strip()
                    if text:
                        yield {"text": text}, path
                except Exception:
                    continue


def list_raw_files(raw_dir):
    """raw_dir 하위 처리 가능한 파일 목록 반환 (sorted, deterministic)"""
    SUPPORTED = (
        ".json", ".jsonl",
        ".json.gz", ".jsonl.gz",
        ".zst", ".json.xz", ".jsonl.xz",
        ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tar.zst",
        ".parquet", ".arrow", ".txt",
    )
    result = []
    for root, _, files in os.walk(raw_dir):
        for fname in sorted(files):
            if any(fname.endswith(ext) for ext in SUPPORTED):
                result.append(os.path.join(root, fname))
    return result
