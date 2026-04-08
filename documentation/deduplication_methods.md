# Deduplication Methods

Detailed doc: [`module/stage2/documents/deduplicator.md`](../module/stage2/documents/deduplicator.md)

## Two-Stage Deduplication

### Stage 1: Exact Deduplication
- Algorithm: SHA-256 hash of full text
- Lookup: O(1) hash set per bucket
- Scope: per bucket (16 buckets)

### Stage 2: Near-Deduplication
- Algorithm: MinHash LSH
- Shingle: 3-gram word shingles (max 10,000 per doc)
- Permutations: 128
- Similarity threshold: 0.85 (Jaccard)
- Scope: per bucket

## Bucket Design

Documents are routed to 16 buckets via MD5(doc_id) % 16.
Each bucket is processed independently in parallel (6 workers).
Deduplication is scoped per bucket — cross-bucket near-duplicates are an accepted trade-off for parallelism.

## Evidence

Per-dataset dedup counts: `evidence/reports/stage2/stage2_report.jsonl`
Fields: `exact_dup`, `near_dup`, `id_dup`, `final`
