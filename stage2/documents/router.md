# router.py

## What it does
Routes each document to a bucket file during the routing phase (Stage 2, Step 1). Uses a deterministic hash of the document ID to assign every document to one of N buckets. The same doc_id will always land in the same bucket across runs, which guarantees that ID-based duplicates are always co-located and catchable by the per-bucket deduplicator.

## Class: Router

### Constructor Parameters

| Parameter | Default | Description |
|---|---|---|
| `bucket_dir` | required | Directory where bucket files are written |
| `num_buckets` | `32` | Total number of buckets to partition documents into |
| `mode` | `"id"` | Routing key — `"id"` uses doc_id, `"content"` uses text field |

### Methods

| Method | Description |
|---|---|
| `route_doc(doc, writer)` | Computes bucket ID for the document and delegates write to the Writer instance. Silently drops documents with no valid routing key |

### Internal Methods

| Method | Description |
|---|---|
| `_hash(value)` | MD5 hash of UTF-8 string, returned as integer |
| `_get_bucket_id(doc)` | Extracts routing key (`id` or `doc_id` field), hashes it, returns `hash % num_buckets`. Returns None if key is missing |

## Routing Formula

```
bucket_id = MD5(doc_id) % num_buckets
```

## Bucket Count Trade-off

| Fewer buckets | More buckets |
|---|---|
| Larger buckets | Smaller buckets |
| Better near-dedup coverage per bucket | Near-dedup misses more cross-bucket duplicates |
| Longer processing time per bucket | Faster per bucket |

Currently set to **32** buckets. With `NUM_WORKERS=10`, each worker handles ~3 buckets sequentially. Minimum useful value equals `NUM_WORKERS` — going below that leaves workers idle.

## Notes
- `id` mode is the default and preferred — routing by doc_id ensures duplicate IDs always land together
- `content` mode routes by text hash — useful if doc_ids are not stable or unique across datasets
- The bucket directory is created automatically on init
- Writing is fully delegated to the `Writer` class — `Router` itself holds no file handles
