# writer.py

## What it does
Handles all file write operations during the routing phase. Maintains a cache of open file handles to avoid repeatedly opening and closing the same bucket file. Used exclusively by `Router` — one `Writer` instance is shared across all `route_doc()` calls within a single routing run.

## Class: Writer

### Constructor Parameters

| Parameter | Default | Description |
|---|---|---|
| `max_open_files` | `128` | Maximum number of file handles kept open simultaneously |

### Methods

| Method | Description |
|---|---|
| `write(bucket_dir, bucket_id, doc)` | Serializes doc as JSONL and appends to the corresponding bucket file. Silently drops documents that fail serialization |
| `flush_all()` | Flushes all open file handles to disk |
| `close_all()` | Closes all open file handles and clears the handle cache |

### Internal Methods

| Method | Description |
|---|---|
| `_get_path(bucket_dir, bucket_id)` | Builds path: `bucket_dir/bucket_{bucket_id}.jsonl` |
| `_get_handle(path)` | Returns cached file handle if open, otherwise opens a new one. Evicts one handle if the cache is full |
| `_evict_one()` | Closes and removes one handle from the cache using `dict.popitem()` (effectively LIFO, not true LRU) |

## File Handle Cache

Opening a file for every document write would be extremely slow at scale. The Writer keeps up to `max_open_files=128` handles open at once. When the limit is reached, one handle is evicted (closed) before opening a new one. With 32 buckets, all handles fit in the cache simultaneously and eviction never triggers.

## Notes
- Bucket files are opened in append mode (`"a"`) — safe to resume routing without overwriting existing data
- `close_all()` must be called after routing completes — called explicitly in `run_routing()` via `writer.close_all()`
- Eviction uses `dict.popitem()` which is LIFO in Python 3.7+, not LRU — acceptable given 32 buckets fit well within the 128-handle limit
- Serialization errors per document are silently swallowed to avoid stopping the full routing run
