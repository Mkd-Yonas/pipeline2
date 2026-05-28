import os
os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "0"
import io
import re
import json
import sys
from datetime import datetime, timezone, timedelta

import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import HfApi
from module.core.language_filter import LanguageFilter
from tqdm import tqdm

ENABLE_ENGLISH_RECHECK = False
UPLOAD_STATS_ALL_PATH = "upload_stats_all.jsonl"

KST = timezone(timedelta(hours=9))

REPO_ID = "mkd-chanwoo/keural-datasets"
SHARDS_DIR = "data/stage2/shards"
STAGE2_REPORT_DIR = "evidence/reports/stage2"
AUDIT_REPORT_DIR = "evidence/reports/audit"


def get_run_stats_path(run_tag):
    return f"upload_stats_{run_tag}.jsonl"


def count_lines(path, chunk_size=1024 * 1024):
    total = 0
    last_byte = None

    with open(path, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            total += chunk.count(b"\n")
            last_byte = chunk[-1]

    if last_byte is not None and last_byte != 0x0A:
        total += 1

    return total

def iter_jsonl_lines_safe(path):
    with open(path, "rb") as f:
        for lineno, raw in enumerate(f, start=1):
            if not raw:
                continue

            try:
                line = raw.decode("utf-8").strip()
            except UnicodeDecodeError as e:
                yield lineno, None, f"decode_error: {e}"
                continue

            if not line:
                continue

            yield lineno, line, None

def parse_args():
    resume = "--resume" in sys.argv
    run_tag = None
    if "--run-tag" in sys.argv:
        idx = sys.argv.index("--run-tag")
        if idx + 1 < len(sys.argv):
            run_tag = sys.argv[idx + 1]
        else:
            raise ValueError("--run-tag value is missing")
    return resume, run_tag


def get_run_tag():
    return datetime.now(KST).strftime("run_%Y%m%d_%H%M%S")


def load_token():
    with open(".env", "r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("HF_TOKEN="):
                return line.strip().split("=", 1)[1]
    return None


def list_domain_dirs(root_dir):
    if not os.path.exists(root_dir):
        return []
    return [
        d for d in sorted(os.listdir(root_dir))
        if os.path.isdir(os.path.join(root_dir, d))
    ]


def list_jsonl_files(domain_dir):
    return [
        f for f in sorted(os.listdir(domain_dir))
        if os.path.isfile(os.path.join(domain_dir, f)) and f.endswith(".jsonl")
    ]


def infer_pyarrow_type(value):
    if isinstance(value, bool):
        return pa.bool_()
    if isinstance(value, int) and not isinstance(value, bool):
        return pa.int64()
    if isinstance(value, float):
        return pa.float64()
    return pa.string()


def build_schema_from_rows(rows):
    column_types = {}

    for row in rows:
        for key, value in row.items():
            inferred = infer_pyarrow_type(value)

            if key not in column_types:
                column_types[key] = inferred
            else:
                prev = column_types[key]
                if prev != inferred:
                    column_types[key] = pa.string()

    fields = [pa.field(col, dtype) for col, dtype in sorted(column_types.items())]
    return pa.schema(fields)


def normalize_value_for_type(value, pa_type):
    if value is None:
        return None

    if pa.types.is_string(pa_type):
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)

    if pa.types.is_int64(pa_type):
        try:
            return int(value)
        except Exception:
            return None

    if pa.types.is_float64(pa_type):
        try:
            return float(value)
        except Exception:
            return None

    if pa.types.is_boolean(pa_type):
        try:
            return bool(value)
        except Exception:
            return None

    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def fetch_existing_repo_files(api):
    try:
        files = api.list_repo_files(repo_id=REPO_ID, repo_type="dataset")
        return set(files)
    except Exception as e:
        print(f"[WARN] failed to list repo files: {e}")
        return set()


def extract_run_tags(existing_repo_files):
    run_tags = set()
    pattern = re.compile(r"^shards/(run_\d{8}_\d{6})/")
    for path in existing_repo_files:
        m = pattern.match(path)
        if m:
            run_tags.add(m.group(1))
    return sorted(run_tags)


def get_latest_run_tag_from_repo(existing_repo_files):
    run_tags = extract_run_tags(existing_repo_files)
    if not run_tags:
        return None
    return run_tags[-1]


def build_upload_summary(run_tag):
    summary = {
        "run_tag": run_tag,
        "created_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S"),
        "domains": {},
        "datasets": {},
    }

    run_stats_path = get_run_stats_path(run_tag)

    if not os.path.exists(run_stats_path):
        return summary

    with open(run_stats_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            try:
                row = json.loads(line)
            except Exception:
                continue

            domain = row.get("domain", "unknown")

            if domain not in summary["domains"]:
                summary["domains"][domain] = {
                    "files": 0,
                    "rows_kept": 0,
                    "rows_filtered_out": 0,
                    "bad_lines": 0,
                    "tokens_kept": 0,
                    "tokens_filtered_out": 0,
                }

            d = summary["domains"][domain]
            d["files"] += 1
            d["rows_kept"] += int(row.get("rows_kept", 0) or 0)
            d["rows_filtered_out"] += int(row.get("rows_filtered_out", 0) or 0)
            d["bad_lines"] += int(row.get("bad_lines", 0) or 0)
            d["tokens_kept"] += int(row.get("tokens_kept", 0) or 0)
            d["tokens_filtered_out"] += int(row.get("tokens_filtered_out", 0) or 0)

            ds_kept = row.get("dataset_tokens_kept", {})
            ds_filtered = row.get("dataset_tokens_filtered", {})

            for ds, val in ds_kept.items():
                if ds not in summary["datasets"]:
                    summary["datasets"][ds] = {
                        "tokens_kept": 0,
                        "tokens_filtered_out": 0,
                    }
                summary["datasets"][ds]["tokens_kept"] += int(val)

            for ds, val in ds_filtered.items():
                if ds not in summary["datasets"]:
                    summary["datasets"][ds] = {
                        "tokens_kept": 0,
                        "tokens_filtered_out": 0,
                    }
                summary["datasets"][ds]["tokens_filtered_out"] += int(val)

    return summary


def read_jsonl_rows(
    jsonl_path,
    domain_name,
    sample_schema_rows=200,
    lang_filter=None,
    enforce_english_only=False,
    min_conf=0.75,
    token_field="tokens_count",
):
    rows = []
    bad_lines = 0
    filtered_out = 0
    kept_tokens = 0
    filtered_tokens = 0

    dataset_tokens_kept = {}
    dataset_tokens_filtered = {}

    total_lines = count_lines(jsonl_path)

    iterator = iter_jsonl_lines_safe(jsonl_path)

    for lineno, line, err in tqdm(
        iterator,
        total=total_lines,
        desc=f"  read {os.path.basename(jsonl_path)}",
        unit="lines",
        leave=False,
    ):
        if err is not None:
            bad_lines += 1
            print(f"[WARN] {jsonl_path}:{lineno} skipped: {err}")
            continue

        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                row = {"text": str(row)}

            row["domain"] = domain_name
            dataset = str(row.get("dataset", "unknown"))

            row_tokens = row.get(token_field, 0)
            try:
                row_tokens = int(row_tokens) if row_tokens is not None else 0
            except Exception:
                row_tokens = 0

            if enforce_english_only:
                text = row.get("text", "")
                if not text:
                    filtered_out += 1
                    filtered_tokens += row_tokens
                    dataset_tokens_filtered[dataset] = (
                        dataset_tokens_filtered.get(dataset, 0) + row_tokens
                    )
                    continue

                lang, conf = lang_filter.detect_language(text)
                if lang != "en" or conf < min_conf:
                    filtered_out += 1
                    filtered_tokens += row_tokens
                    dataset_tokens_filtered[dataset] = (
                        dataset_tokens_filtered.get(dataset, 0) + row_tokens
                    )
                    continue

            rows.append(row)
            kept_tokens += row_tokens
            dataset_tokens_kept[dataset] = (
                dataset_tokens_kept.get(dataset, 0) + row_tokens
            )

        except Exception as e:
            bad_lines += 1
            print(f"[WARN] {jsonl_path}:{lineno} skipped: {e}")

    if not rows:
        return (
            [],
            None,
            bad_lines,
            filtered_out,
            kept_tokens,
            filtered_tokens,
            dataset_tokens_kept,
            dataset_tokens_filtered,
        )

    schema_probe_rows = rows[:sample_schema_rows]
    schema = build_schema_from_rows(schema_probe_rows)

    normalized_rows = []
    for row in rows:
        normalized = {}
        for field in schema:
            col = field.name
            value = row.get(col, None)
            normalized[col] = normalize_value_for_type(value, field.type)
        normalized_rows.append(normalized)

    return (
        normalized_rows,
        schema,
        bad_lines,
        filtered_out,
        kept_tokens,
        filtered_tokens,
        dataset_tokens_kept,
        dataset_tokens_filtered,
    )


def rows_to_parquet_buffer(rows, schema):
    columns = {field.name: [] for field in schema}

    for row in rows:
        for field in schema:
            columns[field.name].append(row.get(field.name, None))

    table = pa.Table.from_pydict(columns, schema=schema)

    buffer = io.BytesIO()
    pq.write_table(table, buffer, compression="snappy")
    buffer.seek(0)
    return buffer


def collect_upload_jobs():
    jobs = []

    if not os.path.exists(SHARDS_DIR):
        return jobs

    domains = list_domain_dirs(SHARDS_DIR)
    for domain in domains:
        local_domain_path = os.path.join(SHARDS_DIR, domain)
        jsonl_files = list_jsonl_files(local_domain_path)

        for fname in jsonl_files:
            jobs.append({
                "domain": domain,
                "jsonl_path": os.path.join(local_domain_path, fname),
                "fname": fname,
            })

    return jobs


def upload_jsonl_as_parquet(api, jsonl_path, domain_name, run_tag, file_idx, total_files, lang_filter, existing_repo_files):
    fname = os.path.basename(jsonl_path)
    repo_fname = fname.replace(".jsonl", ".parquet")
    repo_path = f"shards/{run_tag}/{domain_name}/{repo_fname}"

    if repo_path in existing_repo_files:
        print(f"[SKIP   {file_idx}/{total_files}] already exists: {repo_path}")
        return

    print(
        f"\n[FILE {file_idx}/{total_files}] START "
        f"domain={domain_name} file={fname}"
    )

    enforce_english_only = (domain_name == "english" and ENABLE_ENGLISH_RECHECK)

    if enforce_english_only:
        print(f"[FILE {file_idx}/{total_files}] english-only filtering enabled (lang=en, conf>=0.75)")

    print(f"[FILE {file_idx}/{total_files}] converting JSONL -> rows ...", flush=True)
    rows, schema, bad_lines, filtered_out, kept_tokens, filtered_tokens, dataset_tokens_kept, dataset_tokens_filtered = read_jsonl_rows(
        jsonl_path,
        domain_name=domain_name,
        lang_filter=lang_filter,
        enforce_english_only=enforce_english_only,
        min_conf=0.75,
        token_field="tokens_count",
    )

    if not rows:
        print(
            f"[FILE {file_idx}/{total_files}] SKIP no valid rows "
            f"(bad_lines={bad_lines}, filtered_out={filtered_out}, "
            f"kept_tokens={kept_tokens}, filtered_tokens={filtered_tokens})"
        )
        return

    print(
        f"[FILE {file_idx}/{total_files}] convert done "
        f"rows={len(rows)} bad_lines={bad_lines} filtered_out={filtered_out} "
        f"kept_tokens={kept_tokens} filtered_tokens={filtered_tokens}"
    )

    print(f"[FILE {file_idx}/{total_files}] building parquet buffer ...", flush=True)
    parquet_buffer = rows_to_parquet_buffer(rows, schema)
    parquet_size_mb = parquet_buffer.getbuffer().nbytes / (1024 * 1024)

    print(
        f"[FILE {file_idx}/{total_files}] parquet ready "
        f"size={parquet_size_mb:.2f} MB"
    )

    print(f"[UPLOAD {file_idx}/{total_files}] {repo_path}", flush=True)

    try:
        api.upload_file(
            path_or_fileobj=parquet_buffer,
            path_in_repo=repo_path,
            repo_id=REPO_ID,
            repo_type="dataset",
        )
        existing_repo_files.add(repo_path)

        meta = {
            "run_tag": run_tag,
            "file": fname,
            "domain": domain_name,
            "rows_kept": len(rows),
            "rows_filtered_out": filtered_out,
            "bad_lines": bad_lines,
            "tokens_kept": kept_tokens,
            "tokens_filtered_out": filtered_tokens,
            "dataset_tokens_kept": dataset_tokens_kept,
            "dataset_tokens_filtered": dataset_tokens_filtered,
            "english_filter": enforce_english_only,
            "min_conf": 0.75 if enforce_english_only else None,
            "token_field": "tokens_count",
            "timestamp_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S"),
        }

        with open(UPLOAD_STATS_ALL_PATH, "a", encoding="utf-8") as mf:
            mf.write(json.dumps(meta, ensure_ascii=False) + "\n")

        run_stats_path = get_run_stats_path(run_tag)
        with open(run_stats_path, "a", encoding="utf-8") as mf:
            mf.write(json.dumps(meta, ensure_ascii=False) + "\n")

        print(f"[DONE   {file_idx}/{total_files}] {repo_path}")
    except Exception as e:
        print(f"[ERROR  {file_idx}/{total_files}] {repo_path}: {e}")


def upload_shards_as_parquet(api, run_tag, lang_filter, existing_repo_files):
    if not os.path.exists(SHARDS_DIR):
        print(f"[SKIP] directory not found: {SHARDS_DIR}")
        return

    jobs = collect_upload_jobs()
    total_files = len(jobs)

    if total_files == 0:
        print("[SKIP] no jsonl files found")
        return

    print(f"\n[INFO] total shard files to upload: {total_files}")

    current_domain = None
    for idx, job in enumerate(jobs, start=1):
        domain = job["domain"]

        if domain != current_domain:
            domain_total = sum(1 for x in jobs if x["domain"] == domain)
            print(f"\n[DOMAIN] {domain} | files={domain_total}")
            current_domain = domain

        upload_jsonl_as_parquet(
            api=api,
            jsonl_path=job["jsonl_path"],
            domain_name=domain,
            run_tag=run_tag,
            file_idx=idx,
            total_files=total_files,
            lang_filter=lang_filter,
            existing_repo_files=existing_repo_files,
        )


def upload_reports(api, run_tag, existing_repo_files):
    report_targets = [
        ("stage2", STAGE2_REPORT_DIR, f"reports/stage2/{run_tag}"),
        ("audit", AUDIT_REPORT_DIR, f"reports/audit/{run_tag}"),
    ]

    for label, local_dir, repo_dir in report_targets:
        if not os.path.exists(local_dir):
            print(f"[SKIP] directory not found: {local_dir}")
            continue

        files = [
            f for f in sorted(os.listdir(local_dir))
            if os.path.isfile(os.path.join(local_dir, f))
        ]

        total_files = len(files)
        if total_files == 0:
            print(f"[SKIP] no {label} report files")
            continue

        print(f"\n[{label}] total files={total_files}")

        for idx, fname in enumerate(files, start=1):
            repo_path = f"{repo_dir}/{fname}"
            local_path = os.path.join(local_dir, fname)

            if repo_path in existing_repo_files:
                print(f"[SKIP {idx}/{total_files}] already exists: {repo_path}")
                continue

            print(f"[UPLOAD {idx}/{total_files}] {repo_path}", flush=True)

            try:
                api.upload_file(
                    path_or_fileobj=local_path,
                    path_in_repo=repo_path,
                    repo_id=REPO_ID,
                    repo_type="dataset",
                )
                existing_repo_files.add(repo_path)
                print(f"[DONE   {idx}/{total_files}] {repo_path}")
            except Exception as e:
                print(f"[ERROR  {idx}/{total_files}] {repo_path}: {e}")


def upload_run_meta(api, run_tag, existing_repo_files):
    meta = {
        "run_tag": run_tag,
        "created_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S"),
        "source_format": "jsonl",
        "uploaded_format": "parquet",
        "shards_dir": SHARDS_DIR,
        "repo_id": REPO_ID,
    }

    content = json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8")
    buffer = io.BytesIO(content)

    repo_path = f"shards/{run_tag}/run_meta.json"

    if repo_path in existing_repo_files:
        print(f"[SKIP] already exists: {repo_path}")
        return

    print(f"[UPLOAD] {repo_path}", flush=True)
    try:
        api.upload_file(
            path_or_fileobj=buffer,
            path_in_repo=repo_path,
            repo_id=REPO_ID,
            repo_type="dataset",
        )
        existing_repo_files.add(repo_path)
        print(f"[DONE] {repo_path}")
    except Exception as e:
        print(f"[ERROR] {repo_path}: {e}")


def upload_upload_stats_and_summary(api, run_tag, existing_repo_files):
    run_stats_path = get_run_stats_path(run_tag)

    if os.path.exists(run_stats_path):
        stats_repo_path = f"shards/{run_tag}/upload_stats.jsonl"
        if stats_repo_path in existing_repo_files:
            print(f"[SKIP] already exists: {stats_repo_path}")
        else:
            print(f"[UPLOAD] {stats_repo_path}", flush=True)
            try:
                api.upload_file(
                    path_or_fileobj=run_stats_path,
                    path_in_repo=stats_repo_path,
                    repo_id=REPO_ID,
                    repo_type="dataset",
                )
                existing_repo_files.add(stats_repo_path)
                print(f"[DONE] {stats_repo_path}")
            except Exception as e:
                print(f"[ERROR] {stats_repo_path}: {e}")

    summary = build_upload_summary(run_tag)
    summary_bytes = json.dumps(summary, ensure_ascii=False, indent=2).encode("utf-8")
    summary_buffer = io.BytesIO(summary_bytes)

    summary_repo_path = f"shards/{run_tag}/upload_summary.json"
    if summary_repo_path in existing_repo_files:
        print(f"[SKIP] already exists: {summary_repo_path}")
        return

    print(f"[UPLOAD] {summary_repo_path}", flush=True)
    try:
        api.upload_file(
            path_or_fileobj=summary_buffer,
            path_in_repo=summary_repo_path,
            repo_id=REPO_ID,
            repo_type="dataset",
        )
        existing_repo_files.add(summary_repo_path)
        print(f"[DONE] {summary_repo_path}")
    except Exception as e:
        print(f"[ERROR] {summary_repo_path}: {e}")


def resolve_run_tag(api, resume, explicit_run_tag, existing_repo_files):
    if explicit_run_tag:
        print(f"[INFO] using explicit run tag: {explicit_run_tag}")
        return explicit_run_tag

    if resume:
        latest = get_latest_run_tag_from_repo(existing_repo_files)
        if latest:
            print(f"[INFO] resume mode: latest run tag from repo = {latest}")
            return latest
        print("[WARN] resume mode requested but no existing run tag found in repo")
        new_tag = get_run_tag()
        print(f"[INFO] starting new run tag: {new_tag}")
        return new_tag

    new_tag = get_run_tag()
    print(f"[INFO] starting new run tag: {new_tag}")
    return new_tag


def main():
    token = load_token()
    if not token:
        raise ValueError("HF_TOKEN not found in .env")

    resume, explicit_run_tag = parse_args()

    api = HfApi(token=token)
    existing_repo_files = fetch_existing_repo_files(api)
    run_tag = resolve_run_tag(api, resume, explicit_run_tag, existing_repo_files)
    lang_filter = LanguageFilter("lid.176.bin")

    print(f"\n[INFO] repo: {REPO_ID}")
    print(f"[INFO] run tag: {run_tag}")
    print(f"[INFO] source shards: {SHARDS_DIR}")
    print(f"[INFO] english recheck: {ENABLE_ENGLISH_RECHECK}")
    print(f"[INFO] resume: {resume}")

    upload_shards_as_parquet(api, run_tag, lang_filter, existing_repo_files)
    upload_run_meta(api, run_tag, existing_repo_files)
    upload_upload_stats_and_summary(api, run_tag, existing_repo_files)
    upload_reports(api, run_tag, existing_repo_files)

    print("\n===== STAGE2 upload complete =====")


if __name__ == "__main__":
    main()