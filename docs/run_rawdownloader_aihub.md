# run_rawdownloader_aihub.py

## What it does
Downloads raw datasets from AIHub using the official `aihubshell` CLI tool. Reads dataset keys and expected sizes from `config/ai_hub.yaml`, authenticates via API key in `.env`, downloads each dataset into `data/raw/{dataset_name}/`, extracts all zip files, and writes download metadata to `data/raw_meta/{dataset_name}.json`. Skips datasets that are already marked as completed in their metadata file.

## Entry Point

`run_aihub_downloader()` — iterates over all datasets defined in `config/ai_hub.yaml` and downloads each one sequentially.

## Key Functions

| Function | Description |
|---|---|
| `run_aihub_download(dataset_key, api_key, save_path, expected_total_bytes)` | Spawns `aihubshell -mode d` as a subprocess. Runs a background monitor thread that prints download speed, progress %, and ETA every 2 seconds |
| `extract_zips(path)` | Finds all `.zip` files under the path recursively, extracts them with progress display, then deletes the zip files after successful extraction |
| `monitor_aihub_progress(save_path, stop_event, expected_total_bytes)` | Background thread. Polls directory size every 2 seconds and prints speed/ETA. Shows percentage if `expected_total_bytes` is provided, otherwise shows elapsed time only |
| `load_config()` | Loads `config/ai_hub.yaml` and returns the `datasets` section |
| `load_env()` | Reads `AIHUB_API_KEY` from `.env` file |
| `save_metadata(meta_path, meta)` | Writes download metadata as JSON |
| `get_dir_stats(path)` | Returns `(total_bytes, file_count)` for a directory tree |

## Download Flow

```
ai_hub.yaml → dataset_key + expected_total_gb
     ↓
aihubshell subprocess (cwd=save_path)
     ↓
monitor thread (speed / % / ETA)
     ↓
extract_zips() → delete .zip after extraction
     ↓
raw_meta/{name}.json (status: completed / partial / failed)
```

## Metadata Schema (`data/raw_meta/{name}.json`)

| Field | Description |
|---|---|
| `dataset` | Dataset name from config |
| `type` | Always `"aihub"` |
| `dataset_key` | AIHub numeric dataset key |
| `download_path` | Absolute path to downloaded files |
| `status` | `"completed"` / `"partial"` / `"failed"` |
| `ready_for_pipeline` | `true` only if status is completed and files exist |
| `total_size_bytes` | Total size of downloaded and extracted files |
| `file_count` | Number of files in the download directory |
| `timestamp_start` / `timestamp_end` | KST timestamps |

## Resume Behavior
If `data/raw_meta/{name}.json` exists with `status: completed` and the download path contains files, the dataset is skipped. There is no partial-download resume — interrupted downloads restart from scratch.

## Notes
- API key must be in `.env` as `AIHUB_API_KEY=...`
- `aihubshell` binary must exist at `./aihubshell` relative to the working directory
- `expected_total_gb` in the config is optional — omitting it disables the progress percentage display
- stdout and stderr from `aihubshell` are suppressed (`subprocess.DEVNULL`) — only the monitor thread output is shown
