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
```

파이프라인이 완료되면 차트 생성(`run_generate_charts.py`)과 최종 리포트(`final_report.py`)는 **자동으로 실행**된다.
각 stage 완료 시마다 `daily_report.py --save`도 자동 실행된다.

**Optional — inspect collected data at any stage:**
```bash
python scripts/sample_viewer.py stage0   # normalized data samples
python scripts/sample_viewer.py stage1   # stage1 filtered samples
python scripts/sample_viewer.py stage2   # final deduped shard samples
```

**Optional — daily progress report (수동):**
```bash
python scripts/daily_report.py           # print to terminal
python scripts/daily_report.py --save    # save to logs/daily_reports/report_YYYY-MM-DD.txt
```

**If disk space is insufficient — upload completed datasets to HuggingFace:**
```bash
nohup python -u scripts/upload_to_hf.py --stage0      >> logs/upload_log.txt 2>&1 &  # raw data
nohup python -u scripts/upload_to_hf.py --normalized  >> logs/upload_log.txt 2>&1 &  # normalized data
nohup python -u scripts/upload_to_hf.py --stage1      >> logs/upload_log.txt 2>&1 &  # middle data
nohup python -u scripts/upload_to_hf.py --stage2      >> logs/upload_log.txt 2>&1 &  # final data
```
> Already uploaded files are skipped automatically (resume-safe).

**For large folders (>10GB), use upload-large-folder:**
```bash
hf upload-large-folder mkd-chanwoo/keural-pretraining-dataset-raw ./data/raw/{dataset_name} --repo-type dataset
```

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

> Target tokens below are pre-dedup estimates. Actual post-dedup yield is lower.

### English

| Dataset | HuggingFace | Target (pre-dedup) |
|---------|-------------|--------|
| gutenberg | sedthh/gutenberg_english | 40B |
| openwebtext | Skylion007/openwebtext | 40B |
| ccnews | stanford-oval/ccnews | 40B |
| falcon-refinedweb | tiiuae/falcon-refinedweb | 80B |
| fineweb | HuggingFaceFW/fineweb | 80B |
| fineweb_edu | HuggingFaceFW/fineweb-edu | 40B |
| wikipedia | wikimedia/wikipedia | 20B |

### Korean

| Dataset | HuggingFace / Source | Target (pre-dedup) |
|---------|----------------------|--------|
| namuwiki | heegyu/namuwiki-extracted | 20B |
| wikipedia_ko | lcw99/wikipedia-korean-20240501 | 10B |
| oscar_ko_only | lcw99/oscar-ko-only | 40B |
| korean_webtext | HAERAE-HUB/KOREAN-WEBTEXT | 40B |
| hplt_korean | HPLT/HPLT2.0_cleaned | 40B |
| culturax_ko | uonlp/CulturaX | 60B |
| aihub_modu | AIHub | 60B |
| aihub_books | AIHub | no limit (small dataset) |
| aihub_online_colloquial | AIHub | 10B |

### Code

| Dataset | HuggingFace | Target (pre-dedup) |
|---------|-------------|--------|
| github-top-code | ronantakizawa/github-top-code | 20B |
| codeparrot_clean | codeparrot/codeparrot-clean | 40B |
| starcoderdata | bigcode/starcoderdata | 40B |

### Science

| Dataset | HuggingFace | Target (pre-dedup) |
|---------|-------------|--------|
| arxiv | KiteFishAI/arxiv-tex-corpus-full | 20B |
| open-web-math | open-web-math/open-web-math | 40B |
| peS2o | allenai/peS2o | 40B |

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
│   ├── core/                    # filters (language, quality, toxicity, ...) + pipeline_progress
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
├── scripts/
│   ├── upload_to_hf.py          # 통합 HF 업로드 (--stage0 / --normalized / --stage1)
│   ├── upload_shards_to_hf.py   # shard 단위 HF 업로드 (중간 버전)
│   ├── upload_shards_to_hf2.py  # Stage2 최종 shard → Parquet 변환 후 HF 업로드
│   ├── upload_raw_to_hf.py
│   ├── upload_normalized_to_hf.py
│   ├── upload_middle_to_hf.py
│   ├── upload_peS2o_part2.py
│   ├── bigsize_upload.py        # 대용량 normalized JSONL N등분 → HF 업로드
│   ├── uploaded_report.py       # 업로드 통계 리포트 (upload_stats_all.jsonl 기반)
│   ├── daily_report.py          # 파이프라인 진행상황 리포트 (stage 완료마다 자동 실행)
│   ├── run_generate_charts.py   # 차트 생성 (파이프라인 완료 시 자동 실행)
│   ├── final_report.py          # 최종 감사 리포트 (파이프라인 완료 시 자동 실행)
│   ├── sample_viewer.py         # 각 스테이지 샘플 확인
│   └── check.py                 # Stage2 shard 샘플 품질 검사 (언어 순도, 스팸, 반복, 인코딩)
├── run_pipeline.py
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

1. **Routing** — MD5(doc_id) % 16 buckets (deterministic, crash-safe with flag)
2. **Bucket processing** — parallel dedup per bucket (configurable workers)
3. **Sharding** — domain-based JSONL shards, 500,000 docs per shard

### Deduplication

| Method | Algorithm |
|--------|-----------|
| Exact | SHA-256 hash |
| Near | MinHash LSH (128 perm, 3-gram, threshold 0.85, max 10,000 shingles per doc) |

### Resume Behavior

- Routing: `routing_done.flag` + `clearing_done.flag`
- Bucket: per-bucket `.ckpt` file (saved every 1,000 docs)
- Completed buckets: `done: true` in ckpt — skipped on restart, reflected in progress from the start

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

**Script:** `scripts/sample_viewer.py`

```bash
python scripts/sample_viewer.py stage0   # normalized data
python scripts/sample_viewer.py stage1   # stage1 filtered
python scripts/sample_viewer.py stage2   # final deduped shards
```

- 4 random samples per dataset/domain
- Text truncated to 300 characters
- Read-only, reservoir sampling

---

## 12. Sample Quality Review

**Script:** `scripts/check.py`

Stage2 shard에서 랜덤 샘플링 후 품질을 검사한다.

```bash
python scripts/check.py           # terminal output only
python scripts/check.py --save    # save to logs/sample_reviews/sample_review_YYYY-MM-DD.json
```

| Check | 기준 |
|-------|------|
| Language purity | FastText → ko/en/other 비율 |
| Spam | EN/KO 스팸 키워드, 반복 문자 10회 이상 |
| Repeated content | 라인 유일성 비율 < 30% |
| Broken encoding | `\ufffd` / `▯` 비율 > 2% |

---

## 13. Upload Report

**Script:** `scripts/uploaded_report.py`

업로드 완료된 토큰 통계를 `upload_stats_all.jsonl` 기반으로 집계한다.

```bash
python scripts/uploaded_report.py           # 전체 누적 통계
python scripts/uploaded_report.py --save    # logs/uploaded_reports/uploaded_report_all.txt 저장
python scripts/uploaded_report.py --run-tag run_20260406_163613           # 단일 run 통계
python scripts/uploaded_report.py --run-tag run_20260406_163613 --save    # 단일 run 저장
```

**출력 항목:**
- 전체: rows_kept / rows_filtered_out / tokens_kept / tokens_filtered
- Domain별: 파일 수, kept/filtered 토큰
- Dataset별: kept/filtered 토큰

---

## 14. Chart Generation & Report

파이프라인 완료 시 자동 실행된다. 수동 실행이 필요한 경우:

```bash
python scripts/run_generate_charts.py
python scripts/final_report.py
```

**생성 차트 (`evidence/charts/`):**

| 파일 | 내용 |
|------|------|
| `dataset_tokens.png` | 데이터셋별 토큰 수 (dataset_meta.jsonl 기반) |
| `domain_tokens.png` | 도메인별 토큰 진행률 vs 목표 (stage2_report.jsonl 기반) |
| `status_distribution.png` | Stage1 필터 분류 비율 (pass/quality/lang_low/toxic 전체 합산) |
| `token_histogram.png` | 데이터셋별 평균 토큰/문서 분포 |
| `language_purity.png` | 데이터셋별 언어 필터 통과/필터 비율 (upload_stats_all.jsonl 기반) |
| `dedup_impact.png` | 데이터셋별 exact_dup + near_dup 제거 수 (stage2_report.jsonl 기반) |
| `cumulative_tokens.png` | 시간순 누적 토큰 증가 (stage2_report.jsonl timestamp 기반) |
| `pipeline_stats.csv` | 전체 Stage1/Stage2/Upload 통계를 하나의 CSV로 정리 |

**Audit report:**
- `evidence/reports/audit/full_audit.json` — Stage1 + Stage2 전 데이터셋 통합 감사 요약

---

## 15. Daily Progress Report

**Script:** `scripts/daily_report.py`

각 stage 완료 시 자동 실행(`--save` 포함). 수동 실행이 필요한 경우:

```bash
python scripts/daily_report.py           # print to terminal
python scripts/daily_report.py --save    # save to logs/daily_reports/report_YYYY-MM-DD.txt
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
0 0 * * * cd /home/work/trainee/pipeline && python scripts/daily_report.py --save
```

**Sources read:**
- `data/raw_meta/` — download status
- `data/normalized_meta/` — normalization stats
- `evidence/reports/stage1_reports/` — stage1 filter reports
- `checkpoint/stage2_checkpoint/*.ckpt` — bucket progress + token counts
- `data/stage2/buckets/*.flag` — routing status

---

## 16. HuggingFace Upload

### 중간 단계 업로드: `upload_to_hf.py`

| 옵션 | 대상 | HF 레포 |
|------|------|---------|
| `--stage0` | raw data | `mkd-chanwoo/keural-pretraining-dataset-raw` |
| `--normalized` | normalized data | `mkd-chanwoo/keural-normalized` |
| `--stage1` | middle data (stage1 출력) | `mkd-chanwoo/keural-middle` |

```bash
nohup python -u scripts/upload_to_hf.py --stage0     >> logs/upload_log.txt 2>&1 &
nohup python -u scripts/upload_to_hf.py --normalized >> logs/upload_log.txt 2>&1 &
nohup python -u scripts/upload_to_hf.py --stage1     >> logs/upload_log.txt 2>&1 &
```

- 완료된 데이터셋만 업로드 (미완료 스킵)
- 이미 업로드된 파일 자동 스킵 (resume-safe)

---

### 최종 Stage2 업로드: `upload_shards_to_hf2.py`

Stage2 shard JSONL → **Parquet** 변환 후 HuggingFace에 업로드.
업로드 시 영어 재검증(ENABLE_ENGLISH_RECHECK) 옵션 포함.

```bash
python scripts/upload_shards_to_hf2.py                         # 새 run_tag로 시작
python scripts/upload_shards_to_hf2.py --resume                # 마지막 run_tag 이어서
python scripts/upload_shards_to_hf2.py --run-tag run_20260406_163613  # 특정 run_tag 지정
```

| 항목 | 내용 |
|------|------|
| HF 레포 | `mkd-chanwoo/keural-datasets` |
| 소스 | `data/stage2/shards2/{domain}/*.jsonl` |
| 업로드 형식 | `shards/{run_tag}/{domain}/*.parquet` |
| 통계 기록 | `upload_stats_all.jsonl`, `upload_stats_{run_tag}.jsonl` |
| 리포트도 업로드 | `evidence/reports/stage2/`, `evidence/reports/audit/` |

---

### 대용량 파일 분할 업로드: `bigsize_upload.py`

10GB+ normalized JSONL을 N등분하여 업로드. peS2o, falcon-refinedweb, starcoderdata 등 대용량 데이터셋용.

```bash
python scripts/bigsize_upload.py --peS2o
python scripts/bigsize_upload.py --peS2o --parts 5
python scripts/bigsize_upload.py --falcon-refinedweb --parts 3
```

- 이미 업로드된 파트 자동 스킵 (resume-safe)
- 임시 파일(`/tmp/`)로 분할 후 업로드 → 삭제

---

## 17. Summary

| Property | Detail |
|----------|--------|
| Total target | 500B tokens |
| Domains | English (175B) / Korean (175B) / Code (75B) / Science (75B) |
| Dedup | Exact (SHA-256) + Near (MinHash LSH, max 10,000 shingles/doc) |
| Tokenizer | keural_tokenizer (SentencePiece) |
| Parallelism | Stage1: multiprocessing queue / Stage2: 16-bucket pool |
| Resume | Every stage fully resumable |
| Download limit | 150GB per dataset |
