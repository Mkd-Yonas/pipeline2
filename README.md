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
python final_report.py
```

- `run_pipeline.py`: full pipeline execution
- `run_generate_charts.py`: chart generation
- `python final_report.py`: audit reporter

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
## 3.5 Dataset Configuration

## Dataset List

| Dataset Name | HF Name | Config | Split | Field | Domain | Language | Streaming | URL |
|--------------|--------|--------|-------|-------|--------|----------|-----------|-----|
| openwebtext  | openwebtext | plain_text | train | text | english | en | false | https://huggingface.co/datasets/openwebtext |
| namuwiki     | heegyu/namuwiki-extracted | None | train | text | korean | ko | false | https://huggingface.co/datasets/heegyu/namuwiki-extracted |

---
### Template

### Template (for adding new datasets)

| Dataset Name | HF Name | Config | Split | Field | Domain | Language | Streaming | URL |
|--------------|--------|--------|-------|-------|--------|----------|-----------|-----|
| <name> | <hf_name> | <config_or_None> | <split> | <field> | <domain> | <lang> | <true/false> | <url> |

---

### Notes

- Add new rows to extend datasets
- `Domain` must match quota configuration
- `Field` must be the text column
- `Streaming` controls download mode
- Keep naming consistent with YAML config

```yaml
datasets:

  <dataset_name>:
    hf_name: <huggingface_dataset_name>
    config: <config_name_or_None>
    split: <train/validation/test>
    field: <text_field_name>
    domain: <english | korean | code | science>
    language: <language_code>
    streaming: <true | false>
    url: <dataset_url>
```

---

### Example

```yaml
datasets:

  # =========================
  # 🌍 ENGLISH
  # =========================
  openwebtext:
    hf_name: openwebtext
    config: plain_text
    split: train
    field: text
    domain: english
    language: en
    streaming: false
    url: https://huggingface.co/datasets/openwebtext

  # =========================
  # 🇰🇷 KOREAN
  # =========================
  namuwiki:
    hf_name: heegyu/namuwiki-extracted
    config: None
    split: train
    field: text
    domain: korean
    language: ko
    streaming: false
    url: https://huggingface.co/datasets/heegyu/namuwiki-extracted
```

---

### How to Add a New Dataset

1. Add a new entry under `datasets:`
2. Include the required fields:

- `hf_name` (required)
- `split`
- `field`
- `domain`
- `streaming`

3. Recommended fields:

- `language`
- `url`
- `config`

---

### Notes

- `config: None` → uses default configuration
- `field` must point to the text column
- `domain` is directly tied to the token quota system (critical)
- `streaming=false` → full download  
- `streaming=true` → streaming mode

---

### Naming Conventions

- Dataset key: **snake_case**
- Domain: **lowercase (english / korean / code / science)**
- Language: **ISO codes (en, ko, etc.)**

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

### Final Outputs

```
data/stage2/shards/{domain}/shard_{k}.jsonl      # final cleaned corpus
data/metadata/document_meta_{pid}.jsonl         # document-level processing log
data/metadata/dataset_meta.jsonl                # dataset-level token stats
reports/audit/dataset_audit.json                # global audit summary
reports/stage2/stage2_report.jsonl              # stage2 processing report
```

Example (shard format):
```json
{
  "id": "...",
  "text": "...",
  "dataset": "...",
  "domain": "...",
  "tokens_count": 123,
  "char_count": 456
}
```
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
