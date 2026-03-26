# downloader_raw.py

## What it does
Two classes for managing raw download state and validating downloaded files.

---

## Class: DownloadCheckpoint

Tracks per-dataset download progress in `download_checkpoint/download_checkpoint.json`. Allows the downloader to resume from the last saved index if interrupted.

### Methods

| Method | Description |
|---|---|
| `load()` | Returns full checkpoint state as dict, or None if file does not exist |
| `save(dataset_name, index, status)` | Saves current index and status (`running` or `done`) with KST timestamp. Uses atomic write (`.tmp` → replace) to prevent corruption |
| `get_index(dataset_name)` | Returns last saved index for a dataset, or 0 if not found |
| `is_done(dataset_name)` | Returns True if dataset status is `done` |
| `exists(dataset_name)` | Returns True if dataset has any checkpoint entry |
| `clear(dataset_name)` | Deletes checkpoint for one dataset, or all if no name given |

### Checkpoint Format
```json
{
  "openwebtext": {
    "last_index": 80000,
    "status": "done",
    "updated_at": "2026-03-25T17:07:35.546+09:00"
  }
}
```

---

## Class: IntegrityValidator

Validates a raw JSONL file for encoding errors and corrupted lines after download.

### Validation Criteria

| Check | Threshold | Action |
|---|---|---|
| UTF-8 decoding | Any failure | Count as encoding error |
| Replacement character `\uFFFD` | Any presence | Count as encoding error |
| JSON parse | Any failure | Count as corrupted line |
| Encoding error ratio | > 5% of total lines | Mark file as invalid |

### Notes
- Validation result is saved to `logs/downloader_log/{dataset_name}.json`
- Returns `True` only if zero corrupted lines, zero encoding errors, and error ratio ≤ 5%
