# Savepoint1.py

## What it does
Stage1 processing progress tracker. Saves and loads the current processing state per dataset to `savepoint/stage1_savepoint.json`, allowing the pipeline to resume from where it left off if interrupted.

## Key Methods

| Method | Description |
|---|---|
| `load(dataset)` | Returns saved state for a dataset, or `None` if not found |
| `save(dataset, state)` | Writes current index + stats to the savepoint file with KST timestamp |

## Savepoint Format
```json
{
  "openwebtext": {
    "index": 80000,
    "stats": {
      "processed": 0,
      "non_text": 0,
      "norm_fail": 0,
      "quality": 159,
      "lang_low": 440,
      "toxic": 21750,
      "tokens_est": 0
    },
    "updated_at": "2026-03-25T17:07:35.546+09:00"
  }
}
```

## Notes
- Savepoint is updated periodically during Stage1 processing loop
- On resume, Stage1 reads `index` to skip already-processed documents
- Each dataset has its own entry — one dataset resuming does not affect others
