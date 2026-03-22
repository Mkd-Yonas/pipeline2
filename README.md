# Keural Foundation Model Dataset Pipeline

## 1. Production Goal

This project builds a **production-grade dataset pipeline** for large-scale foundation model training, aligned with the Keural data engineering guideline.

The pipeline guarantees:

- High-quality text corpus
- Strict domain-based token balancing
- Full deduplication (exact + near)
- Token-level accounting using a fixed tokenizer
- End-to-end reproducibility
- Auditability with metadata, logs, and reports

The system is designed as a **modular, restartable, multi-stage pipeline**.

---

## 2. Quick Start

```bash
python run_pipeline.py
python run_generate_charts.py
```

- `run_pipeline.py`: full pipeline execution
- `run_generate_charts.py`: chart generation

---

## 3. Dataset Composition (TBD)

⚠️ This section will be updated as more datasets are added.

- Multi-source datasets (HuggingFace)
- Domain-based organization
- Token quota enforcement

Planned:

- Dataset expansion
- Source contribution tracking
- Domain balancing refinement

# Domain Token Targets

| Domain   | Target Tokens | Percentage |
|----------|--------------|------------|
| English  | 900,000,000  | 45%        |
| Korean   | 900,000,000  | 45%        |
| Code     | 100,000,000  | 5%         |
| Science  | 100,000,000  | 5%         |
| **Total**| **2,000,000,000** | **100%** |

# Configuration

```yaml
tokenizer_path: tokenizer/keural_tokenizer.model

global_target_tokens: 2000000000

shard_size_tokens: 50000

deduplication:
  minhash_num_perm: 128
  similarity_threshold: 0.85

language_filter:
  primary: fasttext
  fallback: langdetect
  confidence_threshold: 0.7

quality_filter:
  min_chars: 200
  max_chars: 200000

domains:
  english: 900000000
  korean: 900000000
  code: 100000000
  science: 100000000
```

---

## 4. Repository Structure

```bash
.
├── config/
├── core/
├── stage2/
├── data/
├── reports/
├── logs/
├── charts/
├── core/
├── download_checkpoint/
├── globalcheckpoint/
├── savepoint/
├── stage2_checkpoint/
├── tokenizer/
├── utils/
├── run_pipeline.py
├── run_rawdownloader.py
├── run_normalizer2.py
├── paralized_pipeline1.py
├── paralized_pipeline2.py
├── run_downloader.py - old version
├── run_normalizer.py - old version
├── README.md
├── requirements.txt
└── run_generate_charts.py
```

---

## 5. Stage0: Raw Downloader

**Script:** `run_rawdownloader.py`

### Characteristic

- HuggingFace snapshot_download 기반 다운로드
- resume
- monitoring process
- auto save README
- generate metadata

### Design

- raw data overwrite prohibition
- cache separation

---

## 6. Stage0.5: Normalizer

**Script:** `run_normalizer2.py`

### Characteristic

- JSON / JSONL / Parquet → JSONL
- resume
- Chunk-level processing

### Output Schema

```json
{
  "doc_id": "...",
  "source_name": "...",
  "domain": "...",
  "language": "...",
  "text": "...",
  "url": "...",
  "license": "...",
  "source_file": "...",
  "source_index": ...,
  "timestamp": "...",
  "raw_path": "...",
  "processing_version": "v1"
}
```

---

## 7. Stage1: Processing Pipeline

**Script:** `paralized_pipeline1.py`

### Structure

- multiprocessing (50 workers)
- processing by queue 

### Filters

#### 1. Normalization
- custom normalize_text

#### 2. Quality Filter
- length filter
- URL spam delete
- HTML ratio limits
- repetition delete
- boilerplate delete

#### 3. Language Filter
- FastText
- fallback: langdetect
- confidence threshold

#### 4. Toxicity Filter
- profanity filter
- Detoxify model (sampling)

### Output

```json
{
  "dataset": "...",
  "id": "...",
  "domain": "...",
  "text": "...",
  "timestamp": "..."
}
```

---

## 8. Stage2: Dedup + Shard

**Script:** `paralized_pipeline2.py`

### Structure

1. Routing
2. Bucket Processing
3. Sharding

### Technology

#### Deduplication
- Exact: SHA256
- Near: MinHash + LSH (3-gram)

#### Token
- SentencePiece tokenizer - keural tokenizer

#### Audit
- filed verification
- token/char consistency

#### Quota
- token tracking per domain
- warning (50/75/90/95/100%)

#### Sharding
- JSONL shard per domain
- 50k docs per shard

---

## 9. Chart Generation

**Script:** `run_generate_charts.py`

### Charts

- Dataset Processing
- Filter Breakdown
- Domain Token Distribution
- Stage2 Status Distribution
- Tokens per Dataset

→ charts/ save in directory

---

## 10. Summary

This pipeline implements a **production-grade LLM dataset system**:

- Multi-stage pipeline
- Strong validation & audit
- Token-based control
- Domain-balanced dataset
- Fully resumable

Designed for:

- reproducibility
- traceability
- audit readiness
- scalability
