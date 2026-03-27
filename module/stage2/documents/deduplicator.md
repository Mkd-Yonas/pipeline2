# deduplicator.py

## What it does
Two-stage deduplication module used per bucket in Stage 2. First removes exact duplicates via SHA-256 hashing, then removes near-duplicates via MinHash LSH. Both stages operate in-memory and are scoped to a single bucket — there is no cross-bucket deduplication.

## Class: Deduplicator

### Constructor Parameters

| Parameter | Default | Description |
|---|---|---|
| `threshold` | `0.85` | Jaccard similarity threshold for near-duplicate detection |
| `num_perm` | `128` | Number of permutations for MinHash — higher = more accurate, slower |

### Methods

| Method | Description |
|---|---|
| `is_exact_duplicate(text)` | Returns True if SHA-256 hash of text has been seen before. Registers the hash on first occurrence |
| `is_near_duplicate(text, doc_id)` | Returns True if a MinHash-similar document exists in the LSH index. Inserts into index on first occurrence. Returns False for texts shorter than 5 words |
| `summary()` | Returns dict with `total_seen`, `exact_removed`, `near_removed` counts |

### Internal Methods

| Method | Description |
|---|---|
| `_hash_text(text)` | Computes SHA-256 hex digest of UTF-8 encoded text |
| `_create_minhash(text)` | Builds MinHash from 3-gram word shingles. Returns None if fewer than 5 words |

## Deduplication Pipeline

```
text → is_exact_duplicate() → is_near_duplicate() → pass
          (SHA-256 hash)        (MinHash LSH)
```

1. Exact duplicate check — SHA-256 of full text. O(1) lookup via hash set
2. Near duplicate check — 3-gram word shingles → MinHash (128 permutations) → LSH query at threshold 0.85

## Design Trade-off: Per-bucket Scope
Deduplication is intentionally scoped per bucket rather than globally. A global MinHash LSH index across all documents would require all workers to share a single in-memory structure, eliminating parallelism entirely. Per-bucket isolation allows `NUM_WORKERS` buckets to run simultaneously with no cross-process coordination — estimated to be ~100x faster than a fully global approach at the cost of missing near-duplicates that happen to land in different buckets. The routing step (MD5 hash of doc_id) ensures that documents with the same ID always land in the same bucket, so ID-based duplicates are always caught.

## Notes
- Deduplication state is per-instance and per-bucket — each `process_bucket` call creates a fresh `Deduplicator()`
- Cross-bucket near-duplicates are not caught by this module (accepted trade-off for parallelism)
- Texts with fewer than 5 words skip near-dedup entirely and are never inserted into the LSH index
- `doc_id` is used as the LSH key (cast to string) — must be unique within the bucket
