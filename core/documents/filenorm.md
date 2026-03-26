# filenorm.py

## What it does
Normalization checkpoint manager. Tracks per-dataset progress during the normalization stage (Stage 0.5), saving the current line index and document ID so the process can resume from where it left off if interrupted.

## Class: NormalizeCheckpoint

### Methods

| Method | Description |
|---|---|
| `load()` | Returns full checkpoint state as dict, or None if file does not exist |
| `save(dataset, line_idx, doc_id)` | Saves current line index and doc_id with UTC timestamp. Uses atomic write (`.tmp` → replace) to prevent corruption |
| `get(dataset)` | Returns `(line_index, doc_id)` for a dataset, or `(0, 0)` if not found |
| `is_done(dataset)` | Always returns False — not implemented yet |

### Checkpoint Format
```json
{
  "openwebtext": {
    "line_index": 80000,
    "doc_id": 80000,
    "updated_at": "2026-03-25T08:07:35.546+00:00"
  }
}
```

## Notes
- Checkpoint file is saved to `normalize_checkpoint/normalize_checkpoint.json`
- `is_done()` is not yet implemented — completion is determined externally
- Timestamps are stored in UTC (unlike other modules which use KST)
