# checkpoint_stage2.py

## What it does
Stage 2 checkpoint manager. Tracks per-file processing progress during bucket parallel processing, allowing Stage 2 to resume from the last saved line index if interrupted. Thread-safe for future parallel extension.

## Class: Stage2Checkpoint

### Methods

| Method | Description |
|---|---|
| `get(key)` | Returns last processed line index for a file path, or 0 if not found |
| `save(key, value)` | Saves line index for a file path. Thread-safe, uses atomic write |
| `reset()` | Clears all checkpoint state |
| `delete(key)` | Removes a single file entry from the checkpoint |
| `get_all()` | Returns full state dict — for debugging |

### Checkpoint Format
```json
{
  "data/buckets/bucket_0.jsonl": 15400,
  "data/buckets/bucket_1.jsonl": 22853
}
```

## Design Notes
- **Atomic write** — writes to `.tmp` file first, then `os.replace()` to prevent corruption if the process is killed mid-write
- **Thread-safe** — uses `threading.Lock()` on all write operations
- **Corrupt recovery** — if the checkpoint file is unreadable on load, silently resets to empty state
- Checkpoint directory is created automatically on init
