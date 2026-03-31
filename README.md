# Keural Foundation Model Dataset Pipeline

## 1. Production Goal

This project builds a **production-grade dataset pipeline** for large-scale foundation model training, targeting **500B tokens** across four domains.

The pipeline guarantees:

- High-quality text corpus
- Strict domain-based token balancing
- Full deduplication (exact + near)
- Token-level accounting using a fixed tokenizer (keural_tokenizer)
- End-to-end reproducibility
- Auditability with metadata, logs, and reports
- Crash-safe resume at every stage

---

## 2. Prerequisites

Before running the pipeline, create a `.env` file in the project root:

```bash
AIHUB_ID=your_aihub_email
AIHUB_API_KEY=your_aihub_api_key
HF_TOKEN=your_huggingface_token
```

- `AIHUB_ID`: AIHub 계정 이메일 ([aihub.or.kr](https://aihub.or.kr) 가입 필요)
- `AIHUB_API_KEY`: AIHub 마이페이지 → API 키 발급
- `HF_TOKEN`: gated HuggingFace 데이터셋 접근용 (e.g. starcoderdata). [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens) 에서 Read 권한으로 발급

Also run HuggingFace CLI login for gated repos:
```bash
huggingface-cli login
```

> ⚠️ Never commit `.env` to version control.

---

## 3. Quick Start

```bash
python run_pipeline.py
python run_generate_charts.py
python final_report.py
```

- `run_pipeline.py`: full pipeline execution
- `run_generate_charts.py`: chart generation
- `final_report.py`: audit reporter

**Optional — inspect collected data at any stage:**
```bash
python sample_viewer.py stage0   # normalized data samples
python sample_viewer.py stage1   # stage1 filtered samples
python sample_viewer.py stage2   # final deduped shard samples
```

**Optional — daily progress report:**
```bash
python daily_report.py           # print to terminal
python daily_report.py --save    # save to logs/daily_reports/report_YYYY-MM-DD.txt
```

**If disk space is insufficient — upload completed raw datasets to HuggingFace first:**
```bash
nohup python -u upload_raw_to_hf.py >> logs/upload_log.txt 2>&1 &
```
> Uploads all `status: done` datasets to `mkd-chanwoo/keural-pretraining-dataset-raw`. Already uploaded files are skipped. Once upload is confirmed, the local raw data can be safely deleted to free up disk space.

---

## 4. Domain Token Targets

| Domain  | Target Tokens | Share |
|---------|--------------|-------|
| English | 175B         | 35%   |
| Korean  | 175B         | 35%   |
| Code    | 75B          | 15%   |
| Science | 75B          | 15%   |
| **Total** | **500B**   | 100%  |

---

## 5. Dataset Composition

### English

| Dataset | HuggingFace | Target |
|---------|-------------|--------|
| gutenberg | sedthh/gutenberg_english | 20B |
| openwebtext2 | segyges/OpenWebText2 | 20B |
| ccnews | stanford-oval/ccnews | 20B |

### Korean

| Dataset | HuggingFace / Source | Target |
|---------|----------------------|--------|
| namuwiki | heegyu/namuwiki-extracted | 10B |
| wikipedia_ko | lcw99/wikipedia-korean-20240501 | 10B |
| oscar_ko_only | lcw99/oscar-ko-only | 20B |
| aihub_modu | AIHub | 30B |
| aihub_books | AIHub | 10B |
| aihub_online_colloquial | AIHub | 10B |

### Code

| Dataset | HuggingFace | Target |
|---------|-------------|--------|
| github-top-code | ronantakizawa/github-top-code | 10B |
| codeparrot_clean | codeparrot/codeparrot-clean | 20B |

### Science

| Dataset | HuggingFace | Target |
|---------|-------------|--------|
| arxiv | KiteFishAI/arxiv-tex-corpus-full | 10B |
| open-web-math | open-web-math/open-web-math | 20B |
| peS2o | allenai/peS2o | 20B |

---

## 6. Repository Structure

```
.
├── config/
│   ├── pipeline_config.yaml     # global config (token targets, thresholds)
│   ├── datasets.yaml            # dataset list and per-dataset config
│   └── ai_hub.yaml              # AIHub dataset config
├── main_pipeline/
│   ├── paralized_pipeline1.py   # stage1: filter + multiprocessing
│   ├── paralized_pipeline2.py   # stage2: dedup + shard
│   ├── run_rawdownloader.py     # HuggingFace downloader
│   ├── run_rawdownloader_aihub.py
│   ├── run_normalizer2.py       # HuggingFace normalizer
│   └── run_normalizer2_aihub.py # AIHub normalizer
├── module/
│   ├── core/                    # filters (language, quality, toxicity, ...)
│   └── stage2/                  # dedup, router, writer, auditor, ...
├── utils/
├── config/
├── data/                        # pipeline data (gitignored)
├── checkpoint/                  # resume checkpoints (gitignored)
├── logs/                        # pipeline logs (gitignored)
├── evidence/                    # audit reports
├── docs/
├── tokenizer/
│   └── keural_tokenizer.model
├── run_pipeline.py
├── run_generate_charts.py
├── final_report.py
├── sample_viewer.py
├── requirements.txt
└── README.md
```

---

## 7. Stage0: Raw Downloader

**Scripts:** `main_pipeline/run_rawdownloader.py`, `main_pipeline/run_rawdownloader_aihub.py`

- HuggingFace `snapshot_download` based download
- AIHub `aihubshell` based download
- Resume on interrupt
- Real-time speed / ETA monitoring
- Auto zip extraction (AIHub)
- Metadata saved per dataset

---

## 8. Stage0.5: Normalizer

**Scripts:** `main_pipeline/run_normalizer2.py`, `main_pipeline/run_normalizer2_aihub.py`

- JSON / JSONL / Parquet → unified JSONL format
- YAML path expression for nested JSON extraction
- Resume via checkpoint
- 50,000 doc chunk processing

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
  "source_index": 0,
  "timestamp": "...",
  "processing_version": "v1"
}
```

---

## 9. Stage1: Filter Pipeline

**Script:** `main_pipeline/paralized_pipeline1.py`

- Multiprocessing (configurable workers)
- Queue-based producer/consumer
- Resume via savepoint (every 10,000 docs)

### Filters

1. **Text normalization** — whitespace collapse, length check
2. **Quality filter** — min/max char, repetition, boilerplate
3. **Language filter** — FastText (lid.176.bin), confidence threshold 0.7
4. **Toxicity filter** — profanity wordlist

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

## 10. Stage2: Dedup + Shard

**Script:** `main_pipeline/paralized_pipeline2.py`

### Steps

1. **Routing** — MD5(doc_id) % 64 buckets (deterministic, crash-safe with flag)
2. **Bucket processing** — parallel dedup per bucket (configurable workers)
3. **Sharding** — domain-based JSONL shards, 500,000 docs per shard

### Deduplication

| Method | Algorithm |
|--------|-----------|
| Exact | SHA-256 hash |
| Near | MinHash LSH (128 perm, 3-gram, threshold 0.85) |

### Resume Behavior

- Routing: `routing_done.flag` + `clearing_done.flag`
- Bucket: per-bucket `.ckpt` file (saved every 1,000 docs)
- Completed buckets: `done: true` in ckpt — skipped on restart

### Output

```
data/stage2/shards/{domain}/shard_{bucket_id}_{idx}.jsonl
```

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

## 11. Sample Viewer

**Script:** `sample_viewer.py`

```bash
python sample_viewer.py stage0   # normalized data
python sample_viewer.py stage1   # stage1 filtered
python sample_viewer.py stage2   # final deduped shards
```

- 4 random samples per dataset/domain
- Text truncated to 300 characters
- Read-only, reservoir sampling

---

## 12. Chart Generation & Report

```bash
python run_generate_charts.py
python final_report.py
```

- Domain token distribution charts
- Filter breakdown per dataset
- Audit summary

---

## 13. Daily Progress Report

**Script:** `daily_report.py`

Reads pipeline state from checkpoints and reports — fully independent, read-only.

```bash
python daily_report.py           # print to terminal
python daily_report.py --save    # save to logs/daily_reports/report_YYYY-MM-DD.txt
```

**Covers:**
- Stage 0: download status per dataset (completed / in progress / failed)
- Stage 0.5: normalization written docs per dataset
- Stage 1: filter stats per dataset (pass rate, filter breakdown)
- Stage 2: routing status, bucket progress, token progress per domain, tokens per dataset

**Auto-schedule (daily 00:00 KST):**
```bash
crontab -e
# add:
0 0 * * * cd /home/work/trainee/pipeline && python daily_report.py --save
```

**Sources read:**
- `data/raw_meta/` — download status
- `data/normalized_meta/` — normalization stats
- `evidence/reports/stage1_reports/` — stage1 filter reports
- `checkpoint/stage2_checkpoint/*.ckpt` — bucket progress + token counts
- `data/stage2/buckets/*.flag` — routing status

---

## 14. Raw Data Upload

**Script:** `upload_raw_to_hf.py`

Uploads completed raw datasets to HuggingFace: `mkd-chanwoo/keural-pretraining-dataset-raw`

```bash
nohup python -u upload_raw_to_hf.py >> logs/upload_log.txt 2>&1 &
```

- Uploads only datasets with `status: done` in `download_checkpoint.json`
- Each dataset is stored under `{dataset_name}/` folder in the repo
- Already uploaded files are skipped automatically (resume-safe)

---

## 15. Summary

| Property | Detail |
|----------|--------|
| Total target | 500B tokens |
| Domains | English / Korean / Code / Science |
| Dedup | Exact (SHA-256) + Near (MinHash LSH) |
| Tokenizer | keural_tokenizer (SentencePiece) |
| Parallelism | Stage1: multiprocessing queue / Stage2: pool per bucket |
| Resume | Every stage fully resumable |
