# run_normalizer2_aihub.py

## What it does
Converts AIHub raw downloaded files (JSON / JSONL / Parquet) into the pipeline's standard JSONL format. Reads extraction rules from `config/ai_hub.yaml` to navigate nested JSON structures, extracts text fields, and writes normalized documents to `data/normalized/{dataset_name}.jsonl`. Supports checkpoint-based resume and processes datasets in 50,000-document chunks to limit memory usage.

## Entry Point

`run_normalizer_aihub(quota=None)` — iterates over all datasets in `ai_hub.yaml`, skips completed or quota-full datasets, and normalizes each one.

## Key Functions

| Function | Description |
|---|---|
| `load_raw_samples(raw_dir, source)` | Walks the raw directory and yields `(sample_object, file_path)` pairs from all JSON / JSONL / Parquet files. Applies `sample_root` expansion if configured |
| `extract_text_from_sample(sample, source)` | Extracts and joins text fields from a sample dict using dot-path expressions defined in `extraction.paths`. Applies strip, dedup, and min_length filters |
| `extract_values_by_path(obj, path_expr)` | Navigates nested dicts and lists using dot-path syntax (e.g. `paragraphs[].sentences[].text`). `[]` suffix indicates a list to iterate over |
| `extract_sample_objects(sample, sample_root)` | Expands a single raw record into multiple sample objects using `sample_root` path. Returns `[sample]` if `sample_root` is null |
| `count_total_samples(raw_dir, source)` | Counts total sample objects across all files — used to display tqdm progress bar |
| `save_metadata(...)` | Appends normalization run metadata to `data/normalized_meta/{name}.jsonl` |

## YAML Path Syntax

Text extraction paths in `ai_hub.yaml` use dot notation with `[]` for list iteration:

```
paragraphs[].sentences[].text
```

This means: for each item in `paragraphs`, for each item in `sentences`, extract the `text` field. All extracted strings are joined using `join_with` (default: space).

## Normalization Flow

```
data/raw/{name}/ (JSON / JSONL / Parquet)
     ↓
load_raw_samples() → sample objects
     ↓
extract_text_from_sample() → text string
     ↓
doc = {doc_id, source_name, domain, language, text, ...}
     ↓
data/normalized/{name}.jsonl
```

## Output Document Schema

| Field | Description |
|---|---|
| `doc_id` | `{dataset_name}_{sequential_index}` |
| `source_name` | Dataset name from config |
| `domain` | Domain from config (e.g. `korean`) |
| `language` | Language from config |
| `text` | Extracted and joined text |
| `url` | From raw sample if available |
| `license` | From config |
| `source_file` | Path of the source file within raw dir |
| `source_index` | Sample index within the full dataset |
| `processing_version` | `"aihub_v1"` |

## Checkpoint & Resume
Uses `DownloadCheckpoint` from `core/downloader_raw.py`. Saves progress every 10,000 written documents. On restart, resumes from the last saved index. Marks a dataset as `"done"` only when all samples are processed and the 50,000-doc chunk limit was not hit.

## Chunk Limit
Stops after writing 50,000 documents per run (`hit_chunk_limit`). On the next pipeline run, normalization resumes from the checkpoint. This prevents memory buildup and allows the pipeline to interleave normalization with downstream stages.

## Notes
- Supports `.json` (full file load), `.jsonl` (line-by-line), and `.parquet` (PyArrow) input formats
- `sample_root` in config allows a single raw record to expand into multiple documents (e.g. one JSON file containing a list of paragraphs)
- Skips datasets where raw metadata (`data/raw_meta/{name}.json`) does not exist
- `IntegrityValidator` from `core/downloader_raw.py` runs after each dataset to verify output integrity
