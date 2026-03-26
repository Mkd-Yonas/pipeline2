# bucket_worker.py

## What it does
Bucket file manager for Stage 2. Handles listing, counting, retrieving, and optionally deleting bucket files. Does not perform any actual processing — it is a file management utility, not a parallel worker despite the name.

## Class: BucketWorker

### Methods

| Method | Description |
|---|---|
| `list_buckets()` | Returns sorted list of all `bucket_*.jsonl` file paths in the bucket directory |
| `count()` | Returns total number of bucket files |
| `get_bucket(idx)` | Returns file path at given index, or None if out of range |
| `cleanup()` | Deletes all bucket files — optional, called after sharding is complete |

## Notes
- Sorting is deterministic (`sorted()`) — ensures consistent ordering across runs, which is important for reproducibility
- `cleanup()` silently ignores deletion errors
- Actual parallel bucket processing is done in `paralized_pipeline2.py`, not here
