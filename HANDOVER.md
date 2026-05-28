# Keural 데이터 파이프라인 인수인계 문서

> 작성일: 2026-05-28
> 작성자: 인수인계용 내부 문서 — 외부 공개 금지
> "알아서 영어로 번역해서 보시오."

---

## 목차

1. [프로젝트 개요](#1-프로젝트-개요)
2. [환경 설정](#2-환경-설정)
3. [코드 구조 — 어디에 뭐가 있는지](#3-코드-구조--어디에-뭐가-있는지)
4. [파이프라인 실행 방법](#4-파이프라인-실행-방법)
5. [새 데이터셋 추가 방법](#5-새-데이터셋-추가-방법)
6. [지원하는 데이터 형식](#6-지원하는-데이터-형식)
7. [중간 모니터링 방법](#7-중간-모니터링-방법)
8. [샘플 데이터 확인 방법](#8-샘플-데이터-확인-방법)
9. [HuggingFace 업로드 방법](#9-huggingface-업로드-방법)
10. [디스크 용량이 찼을 때](#10-디스크-용량이-찼을-때)
11. [오류 난 데이터셋 체크포인트 지우는 방법](#11-오류-난-데이터셋-체크포인트-지우는-방법)
12. [자주 나오는 오류와 해결법](#12-자주-나오는-오류와-해결법)

---

## 1. 프로젝트 개요

Keural 파운데이션 모델 사전학습용 데이터셋을 수집·정제·중복제거(전처리)하는 파이프라인.

### 도메인별 목표 토큰 (현재 기준)

| 도메인 | 목표 | 비율 |
|--------|------|------|
| English | 175B | 35% |
| Korean | 175B | 35% |
| Code | 100B | 20% |
| Science | 75B | 15% |
| **합계** | **525B** | 100% |

> **향후 확장 안내**
> 이 파이프라인은 1T, 2T 이상으로 목표를 늘려도 구조 변경 없이 운용 가능하다.
> 토큰 목표를 늘리려면 **`config/pipeline_config.yaml`** 의 아래 항목만 수정하면 된다:
>
> ```yaml
> global_target_tokens: 500000000000   # ← 전체 목표 (현재 500B, 예: 1T면 1000000000000)
>
> domains:
>   english: 175000000000              # ← 도메인별 목표 토큰 수 개별 조정 가능
>   korean:  175000000000
>   code:    100000000000
>   science:  75000000000
> ```
>
> 데이터셋별 수집 목표는 **`config/datasets.yaml`** 의 `target_tokens` 항목으로 개별 조정:
>
> ```yaml
>   fineweb:
>     target_tokens: 80000000000   # ← 이 값을 늘리면 해당 데이터셋을 더 많이 수집
>                                  # 단 이것 추정토큰 기반 limit 이므로 원하는 토큰 >                                  # 보다 더 크게 잡는 것을 추천한다
> ```
>
> Stage 2의 쿼터 컨트롤러(`module/stage2/quota_controller.py`)가 도메인별 목표에 맞춰
> 자동으로 샤딩을 멈추므로, 목표값만 늘리면 파이프라인 재실행 시 자동으로 더 수집된다.

### 파이프라인 흐름

```
Stage 0    다운로드       HuggingFace / AIHub → data/raw/
Stage 0.5  정규화         → data/normalized/  (통합 JSONL 포맷)
Stage 1    필터링         → data/middle/       (품질/언어/독성 필터)
Stage 2    중복제거+샤딩  → data/stage2/shards/ (최종 데이터)
(Upload)   HF 업로드     → mkd-chanwoo/keural-datasets (Parquet)
```

---

## 2. 환경 설정

### 필수 파일: `.env`

프로젝트 루트(`/home/work/trainee/pipeline/`)에 `.env` 파일 생성:

```bash
AIHUB_ID=aihub_가입_이메일
AIHUB_API_KEY=aihub_api키
HF_TOKEN=huggingface_토큰
```

- **HF_TOKEN**: [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens) → **Write 권한** 으로 발급
  (Read만 있으면 다운로드는 되지만 업로드 안 됨)
- **AIHUB_API_KEY**: aihub.or.kr 로그인 → 마이페이지 → API 키

> 토큰이 만료되면 업로드 시 `401 Client Error: Invalid username or password` 오류 발생
> → HuggingFace에서 새 토큰 발급 후 `.env`의 `HF_TOKEN=` 값 교체

### 가상환경 활성화

```bash
source /home/work/trainee/venv/bin/activate
cd /home/work/trainee/pipeline
```

### HuggingFace CLI 로그인 (gated 데이터셋용)

```bash
huggingface-cli login
```

---

## 3. 코드 구조 — 어디에 뭐가 있는지

```
pipeline/
├── run_pipeline.py                  ← 전체 파이프라인 진입점 (여기만 실행하면 됨)
│
├── config/
│   ├── datasets.yaml                ← 수집할 데이터셋 목록 + 설정 (새 데이터 추가 시 여기만 수정)
│   ├── pipeline_config.yaml         ← 전역 설정 (토큰 목표, 필터 임계값, 다운로드 용량 제한)
│   └── ai_hub.yaml                  ← AIHub 전용 데이터셋 설정
│
├── main_pipeline/
│   ├── run_rawdownloader.py         ← Stage 0: HuggingFace 다운로드
│   ├── run_rawdownloader_aihub.py   ← Stage 0: AIHub 다운로드
│   ├── run_normalizer2.py           ← Stage 0.5: HuggingFace 데이터 정규화 (JSONL 변환)
│   ├── run_normalizer2_aihub.py     ← Stage 0.5: AIHub 데이터 정규화
│   ├── paralized_pipeline1.py       ← Stage 1: 필터링 (품질/언어/독성), 멀티프로세싱
│   └── paralized_pipeline2.py       ← Stage 2: 중복제거 + 샤딩
│
├── module/
│   ├── core/
│   │   ├── language_filter.py       ← 언어 감지 (FastText lid.176.bin 기반)
│   │   ├── quality_filter.py        ← 품질 필터 (길이, 반복, 보일러플레이트)
│   │   ├── toxicity_filter.py       ← 독성 필터 (욕설 키워드 기반)
│   │   ├── filenorm.py              ← 파일 포맷 정규화 (parquet/json/jsonl → 통합 JSONL)
│   │   ├── pipeline_progress.py     ← 파이프라인 진행상태 추적 (checkpoint/pipeline_progress.json)
│   │   ├── downloader_raw.py        ← DownloadCheckpoint 클래스 내장 — Stage 0.5 정규화 체크포인트 (checkpoint/download_checkpoint/)
│   │   └── Savepoint1.py            ← Stage 1 세이브포인트 (checkpoint/savepoint/stage1_savepoint.json)
│   ├── main_module/
│   │   └── globalcheckpoint.py      ← 전체 파이프라인 round/stage/quota 상태 (checkpoint/globalcheckpoint/)
│   └── stage2/
│       ├── router.py                ← 문서를 16개 버킷으로 라우팅 (MD5 기반)
│       ├── deduplicator.py          ← SHA-256 exact dedup + MinHash LSH near dedup
│       ├── bucket_worker.py         ← 버킷 단위 병렬 처리
│       ├── quota_controller.py      ← 도메인별 토큰 쿼터 관리
│       ├── writer.py                ← 최종 JSONL 샤드 저장
│       ├── auditor.py               ← 감사 리포트 생성
│       └── checkpoint_stage2.py     ← Stage 2 체크포인트 (.ckpt)
│
├── scripts/
│   ├── daily_report.py              ← 진행상황 리포트 (매일 또는 수동 실행)
│   ├── sample_viewer.py             ← 각 스테이지 샘플 텍스트 확인
│   ├── check.py                     ← Stage2(최종 데이터) 품질 검사 (언어 순도, 스팸, 인코딩)
│   ├── upload_to_hf.py              ← 통합 HF 업로드 (stage0/normalized/stage1/stage2)
│   ├── upload_shards_to_hf2.py      ← Stage2 최종 샤드 Parquet 변환 후 HF 업로드
│   ├── uploaded_report.py           ← 업로드 완료 토큰 통계
│   ├── bigsize_upload.py            ← 대용량 파일 분할 업로드 (10GB+)
│   ├── hf_sample_viewer.py          ← HuggingFace 업로드된 데이터 샘플 확인
│   ├── daily_report.py              ← 전체 진행상황 리포트
│   ├── final_report.py              ← 최종 감사 리포트
│   └── run_generate_charts.py       ← 차트 생성 (evidence/charts/)
│
├── data/                            ← 파이프라인 데이터 (gitignore됨, 대용량)
│   ├── raw/                         ← Stage 0 출력 (원본 다운로드)
│   ├── raw_meta/                    ← 다운로드 상태 메타데이터 (JSON)
│   ├── normalized/                  ← Stage 0.5 출력 (통합 JSONL)
│   ├── normalized_meta/             ← 정규화 진행 메타데이터
│   ├── middle/                      ← Stage 1 출력 (필터링된 JSONL)
│   └── stage2/
│       ├── buckets/                 ← Stage 2 라우팅 버킷
│       └── shards/                  ← Stage 2 최종 출력 (도메인별 JSONL 샤드)
│
├── checkpoint/                      ← 재시작용 체크포인트 (gitignore됨)
│   ├── download_checkpoint/
│   ├── savepoint/stage1_savepoint.json
│   ├── stage2_checkpoint/           ← 버킷별 .ckpt 파일
│   └── pipeline_progress.json       ← 전체 스테이지 진행 상태
│
├── evidence/                        ← 감사 리포트, 차트
│   ├── charts/
│   └── reports/
│       ├── stage1_reports/
│       ├── stage2/
│       └── audit/
│
├── logs/                            ← 실행 로그
├── tokenizer/
│   └── keural_tokenizer.model       ← SentencePiece 토크나이저 (토큰 카운팅용)
└── lid.176.bin                      ← FastText 언어 감지 모델
```

---

## 4. 파이프라인 실행 방법

### 전체 파이프라인 실행 (가장 기본)

```bash
cd /home/work/trainee/pipeline
source /home/work/trainee/venv/bin/activate
python run_pipeline.py
```

파이프라인이 Stage 0 → 0.5 → 1 → 2 순서로 자동 실행된다.
**이미 완료된 스테이지는 자동 스킵** (체크포인트 기반 resume).

### 백그라운드 실행 (서버에서 장시간 돌릴 때)

```bash
nohup python -u run_pipeline.py > logs/pipeline.txt 2>&1 &
echo $! > pipeline.pid   # PID 저장
```

종료하려면:
```bash
kill $(cat pipeline.pid)
```

로그 실시간 확인:
```bash
tail -f logs/pipeline.txt
```

### 특정 스테이지만 실행

> **권장:** 모든 스테이지에 resume이 잘 구현돼 있으므로, 중간에 끊겨도 재실행하면 이어서 진행된다.
> 특별한 이유가 없다면 `run_pipeline.py` 로 한 번에 돌리는 것을 강력 권장.

```bash
# Stage 0: 다운로드만
python main_pipeline/run_rawdownloader.py
python main_pipeline/run_rawdownloader_aihub.py  # AIHub 전용

# Stage 0.5: 정규화만
python main_pipeline/run_normalizer2.py
python main_pipeline/run_normalizer2_aihub.py    # AIHub 전용

# Stage 1: 필터링만
python main_pipeline/paralized_pipeline1.py

# Stage 2: 중복제거 + 샤딩만
python main_pipeline/paralized_pipeline2.py
```

---

## 5. 새 데이터셋 추가 방법

### HuggingFace 데이터셋 추가

**`config/datasets.yaml`** 에 항목 추가:

```yaml
datasets:
  # 기존 데이터셋들...

  새_데이터셋_이름:
    hf_name: huggingface계정/레포이름      # HF 데이터셋 ID
    config: None                           # 서브셋 있으면 지정 (예: ko, kor_Hang)
    split: train                           # 보통 train
    field: text                            # 텍스트 필드명 (text, content, document 등)
    domain: korean                         # english / korean / code / science 중 하나
    language: ko                           # ISO 639-1 코드 (ko, en)
    streaming: false                       # 대용량이면 true
    url: https://huggingface.co/datasets/... # 참고용 URL
    target_tokens: 20000000000             # 목표 토큰 수 (pre-dedup 기준, 여유있게 설정)
    type: hugg                             # HuggingFace는 hugg
```

**텍스트 필드명 확인 방법:**
```bash
python3 -c "
from datasets import load_dataset
ds = load_dataset('계정/레포', split='train', streaming=True)
print(next(iter(ds)).keys())
"
```

**추가 후 바로 다운로드:**
```bash
python main_pipeline/run_rawdownloader.py
```
이미 완료된 데이터셋은 스킵되고 새 것만 받음.

### AIHub 데이터셋 추가

AIHub는 HuggingFace와 달리 **사전 승인이 필요**하고, 다운로드 방식도 다르다.

#### 1단계 — AIHub에서 다운로드 승인 받기

1. [aihub.or.kr](https://aihub.or.kr) 로그인
2. 원하는 데이터셋 페이지 → **"신청하기"** 버튼 → 활용 목적 작성 후 제출
3. 승인 즉시 됨
4. 승인 후 마이페이지 → **API 키** 복사 → `.env`의 `AIHUB_API_KEY=` 에 저장

#### 2단계 — 두 config 파일 모두에 추가

AIHub 데이터셋은 **두 파일에 모두** 추가해야 한다.

| 파일 | 역할 |
|------|------|
| `config/datasets.yaml` | Stage 1, Stage 2가 참조 (domain, target_tokens) |
| `config/ai_hub.yaml` | 다운로드 + 정규화가 참조 (dataset_key, extraction) |

**① `config/datasets.yaml`에 추가** (Stage 1/2가 이 파일을 읽음):

```yaml
# config/datasets.yaml
  내_데이터셋_이름:
    hf_name: None       # AIHub는 HF 없음, None으로 채움
    config: None
    split: None
    field: None
    domain: korean      # english / korean / code / science
    language: ko
    streaming: false
    url: https://aihub.or.kr/...   # 참고용
    target_tokens: 30000000000     # 목표 토큰 수
    type: aihub         # ← 이 값이 있어야 HF 다운로더/정규화기가 스킵함
```

**② `config/ai_hub.yaml`에 추가** (다운로드 + 정규화가 이 파일을 읽음):

```yaml
# config/ai_hub.yaml
datasets:
  내_데이터셋_이름:        # datasets.yaml의 키와 동일하게
    type: aihub
    url: https://aihub.or.kr/...
    dataset_key: 624               # URL의 dataSetSn 값
    domain: korean
    language: ko
    license: "AI Hub Terms"
    expected_total_gb: 8.95        # 예상 용량 (진행률 표시용, 없어도 됨)
    extraction:
      paths:
        - "named_entity[].content[].sentence"  # ← JSON 내부 텍스트 추출 경로 (아래 설명 참고)
      join_with: " "
      dedup: true
      strip: true
      min_length: 1
```

**`dataset_key`** 는 데이터셋 URL에서 `dataSetSn=숫자` 부분을 사용한다.
예: `...dataSetSn=624` → `dataset_key: 624`

#### extraction.paths — JSON 구조에서 텍스트 꺼내는 방법

AIHub 데이터는 데이터셋마다 JSON 내부 구조가 다르다.
`extraction.paths`에 JSONPath 스타일로 텍스트 필드 경로를 지정한다.

```
# 예시 JSON 구조:
{
  "named_entity": [
    { "content": [{"sentence": "안녕하세요"}, {"sentence": "반갑습니다"}] }
  ]
}
# → paths: ["named_entity[].content[].sentence"]

# 다른 구조 예시:
{
  "paragraphs": [{"sentences": [{"text": "내용"}]}]
}
# → paths: ["paragraphs[].sentences[].text"]
```

새 데이터셋을 처음 추가할 때는 원시 JSON 파일 하나를 열어서 텍스트가 어느 키에 있는지 먼저 확인해야 한다.

#### 3단계 — 다운로드 실행

```bash
# AIHub 전용 다운로더 (aihubshell 바이너리로 다운로드 후 zip 자동 해제)
python main_pipeline/run_rawdownloader_aihub.py

# 또는 run_pipeline.py에서 자동 실행됨 (type: aihub 감지 → AIHub 다운로더 호출)
```

> **aihubshell**: AIHub 공식 CLI 바이너리로 프로젝트 루트에 있어야 한다.
> 없으면 [aihub.or.kr → 마이페이지 → OpenAPI 안내]에서 다운로드.

#### 요약: HuggingFace vs AIHub 비교

| | HuggingFace | AIHub |
|-|-------------|-------|
| 설정 파일 | `config/datasets.yaml` | `config/ai_hub.yaml` |
| 승인 필요 | 대부분 불필요 | 즉시 |
| 다운로드 | `snapshot_download` | `aihubshell` CLI |
| 파일 형식 | parquet/jsonl 등 | zip 압축 → 자동 해제 |
| 텍스트 추출 | `field:` 키 하나 | `extraction.paths` JSONPath |

### 특정 config(서브셋) 있는 데이터셋

```yaml
  hplt_korean:
    hf_name: HPLT/HPLT2.0_cleaned
    config: kor_Hang    # ← 이렇게 지정
    split: train
    field: text
    domain: korean
    ...
```

### 파일 패턴으로 일부만 받을 때

```yaml
  c4_korean:
    hf_name: allenai/c4
    config: ko
    files_pattern: "multilingual/c4-ko*"  # ← 이 패턴에 맞는 파일만 다운로드
    ...
```

---

## 6. 지원하는 데이터 형식

### 다운로드 시 지원 확장자

다운로드 진행 카운터가 인식하는 파일 형식:

| 형식 | 확장자 |
|------|--------|
| Parquet | `.parquet` |
| JSON | `.json` |
| JSON Lines | `.jsonl` |
| CSV | `.csv` |
| 텍스트 | `.txt` |
| Gzip | `.gz` |
| Zstandard | `.zst` |
| XZ | `.xz` |
| Arrow | `.arrow` |

**새 확장자를 카운터에 추가하려면** `main_pipeline/run_rawdownloader.py` 두 곳 수정:

```python
# 1) count_downloaded_files() — 38번째 줄
if f.endswith(".parquet") or ... or f.endswith(".새확장자"):

# 2) select_files_within_limit() — data_exts 튜플 — 122번째 줄
data_exts = (".parquet", ".json", ".jsonl", ..., ".새확장자")
```

### 정규화 단계 지원 형식 (Stage 0.5)

Stage 0.5 normalizer가 처리할 수 있는 원본 형식:

| 형식 | 설명 |
|------|------|
| `.parquet` | HuggingFace 기본 형식, 자동 처리 |
| `.jsonl` / `.json` | JSON Lines / JSON, 줄 단위 처리 |
| `.json.gz` / `.jsonl.gz` | 위의 gzip 압축본 |
| `.zst` | Zstandard 압축 JSONL |
| `.json.xz` / `.jsonl.xz` | XZ 압축 JSON |
| `.tar` / `.tar.gz` / `.tar.bz2` / `.tar.zst` | TAR 내부의 json/jsonl/parquet 자동 처리 |
| `.arrow` | Apache Arrow IPC 형식 |
| `.txt` | 파일 전체를 하나의 doc으로 처리 |

**새 확장자를 정규화기에 추가하려면** `main_pipeline/run_normalizer2.py` 두 함수를 함께 수정:

- `load_raw_samples()` (62번째 줄) — 실제 파싱 로직
- `count_total_samples()` (142번째 줄) — 진행률 계산용 줄 수 카운터. 이걸 빠뜨리면 진행률이 어긋남

두 함수 모두 `elif fname.endswith(".확장자"):` 분기를 추가하는 패턴이다.

각 형식마다 파싱 방법이 다르기 때문에 기존 코드의 패턴을 참고해서 작성해야 한다:

| 새 파일 형식 | 참고할 기존 패턴 |
|-------------|----------------|
| JSONL 계열 텍스트 | `.jsonl` 분기 — `open()` + `_iter_jsonl_lines()` |
| 압축 JSONL (새 압축 형식) | `.zst` 분기 — 압축 해제 후 `_iter_jsonl_lines()` |
| 컬럼형 바이너리 (새 포맷) | `.parquet` 분기 — 라이브러리로 읽어 `table.to_pylist()` |
| 단순 텍스트 파일 | `.txt` 분기 — `f.read()` 하나를 `{"text": ...}` dict로 yield |
| 아카이브 내 여러 파일 | `.tar` 분기 — `_iter_tar_members()` 패턴 참고 |

> **핵심**: `load_raw_samples()`의 yield 형식은 항상 `(dict, path)` 튜플이어야 한다.
> dict 안에 텍스트 필드명이 있어야 이후 `source["field"]`로 꺼낼 수 있다.
> 예: `yield {"text": "본문"}, path` — `datasets.yaml`의 `field: text`가 이 키를 가리킴

### 출력 형식 — 각 스테이지별

파이프라인의 모든 출력은 **JSONL** (줄마다 JSON 한 개) 형식이다.

**Stage 0.5 출력** (`data/normalized/{dataset}.jsonl`) — HF: [mkd-chanwoo/normalized-datasets-for-koreanLLM](https://huggingface.co/datasets/mkd-chanwoo/normalized-datasets-for-koreanLLM):

```json
{
  "doc_id": "gutenberg_0",
  "source_name": "gutenberg",
  "domain": "english",
  "language": "en",
  "text": "본문 텍스트",
  "url": null,
  "license": null,
  "source_file": "data/raw/gutenberg/train-00001.parquet",
  "source_index": 0,
  "timestamp": "2026-05-28T12:00:00+09:00",
  "raw_path": "data/raw/gutenberg",
  "processing_version": "v2"
}
```

**Stage 1 출력** (`data/middle/{dataset}/`):

Stage 0.5 필드 그대로 유지 + 품질 필터 통과한 문서만 남음.

**Stage 2 출력 (최종)** (`data/stage2/shards/`) — HF: [mkd-chanwoo/keural-datasets](https://huggingface.co/datasets/mkd-chanwoo/keural-datasets):

Stage 2에서 필드가 정리되어 배포용 스키마로 변환됨:

```json
{
  "id": "gutenberg_0",
  "text": "본문 텍스트",
  "dataset": "gutenberg",
  "domain": "english",
  "tokens_count": 512,
  "char_count": 1024,
  "timestamp": "2026-05-28T12:00:00+09:00"
}
```

---

## 7. 중간 모니터링 방법

### 전체 진행상황 확인 (가장 중요)

```bash
python scripts/daily_report.py
```

출력 예시:
```
## Stage 0 — Download
  Completed : 26  / Partial : 1  / Failed : 0
  ...

## Stage 1 — Filter Pipeline
  fineweb    in=56,181,731  passed=49,909,714  (88.8%)
  ...

## Stage 2 — Dedup + Shard
  [Token Progress]
  english    [####################] 104.4%  182.79B / 175.00B
  korean     [###############-----]  77.0%  134.67B / 175.00B
  code       [######################] 116.1%  116.10B / 100.00B
  science    [###################-]  99.0%   74.28B /  75.00B
```

저장하려면:
```bash
python scripts/daily_report.py --save
# 저장 위치: logs/daily_reports/report_YYYY-MM-DD.txt
```

### 파이프라인이 어느 스테이지에 있는지 확인

```bash
cat checkpoint/pipeline_progress.json
```

각 데이터셋별로 `stage0`, `stage1`, `stage2`의 상태(`done` / `running` / 미기록)를 볼 수 있음.

### 업로드 현황 확인

```bash
python scripts/uploaded_report.py             # 전체 누적
python scripts/uploaded_report.py --save      # 파일로 저장
```

---

## 8. 샘플 데이터 확인 방법

### 각 스테이지 샘플 보기

```bash
python scripts/sample_viewer.py stage0   # 정규화된 데이터 (data/normalized/)
python scripts/sample_viewer.py stage1   # 필터링된 데이터 (data/middle/)
python scripts/sample_viewer.py stage2   # 최종 샤드 (data/stage2/shards/)
```

텍스트 전체 보기:
```bash
python scripts/sample_viewer.py stage2 --full
```

### HuggingFace에 업로드된 데이터 샘플 보기

```bash
python scripts/hf_sample_viewer.py --domain korean
python scripts/hf_sample_viewer.py --domain english
```

### Stage 2 품질 검사

```bash
python scripts/check.py           # 터미널 출력
python scripts/check.py --save    # logs/sample_reviews/ 에 저장
```

언어 순도, 스팸, 반복 콘텐츠, 인코딩 깨짐 등을 검사.

---

## 9. HuggingFace 업로드 방법

> ⚠️ 업로드 전 `.env`의 `HF_TOKEN`이 유효한지 반드시 확인할 것
> 만료됐으면 huggingface.co에서 새 토큰(Write 권한) 발급 후 교체

### 중간 단계 업로드

```bash
# Raw 데이터 → mkd-chanwoo/keural-pretraining-dataset-raw
nohup python -u scripts/upload_to_hf.py --stage0 >> logs/upload_log.txt 2>&1 &

# 정규화 데이터 → mkd-chanwoo/keural-normalized
nohup python -u scripts/upload_to_hf.py --normalized >> logs/upload_log.txt 2>&1 &

# Stage1 필터링 데이터 → mkd-chanwoo/keural-middle
nohup python -u scripts/upload_to_hf.py --stage1 >> logs/upload_log.txt 2>&1 &

# Stage2 최종 데이터 → mkd-chanwoo/keural-datasets (Parquet 변환 후 업로드)
nohup python -u scripts/upload_to_hf.py --stage2 >> logs/upload_log.txt 2>&1 &
```

이미 업로드된 파일은 자동 스킵 (중단 후 재실행해도 안전).

### Stage2 최종 업로드 (이어서 하기)

```bash
python scripts/upload_shards_to_hf2.py --resume       # 마지막 run에 이어서
python scripts/upload_shards_to_hf2.py --run-tag run_20260420_145209  # 특정 run 지정
```

### 100GB 넘는 대용량 파일 분할 업로드

```bash
python scripts/bigsize_upload.py --peS2o
python scripts/bigsize_upload.py --peS2o --parts 5       # 5등분
python scripts/bigsize_upload.py --falcon-refinedweb --parts 3
```

### 업로드 후 데이터카드 갱신

`daily_report.py` 출력값 참고해서 HuggingFace 데이터셋 README.md의 토큰 현황 테이블 업데이트.
(업로드 후처리 필터로 제거된 토큰이 있을 수 있으므로 `uploaded_report.py` 값과 교차 확인)

---

## 10. 디스크 용량이 찼을 때

서버 디스크가 꽉 차면 파이프라인이 중단되거나 오류남.
처리 순서대로 지우면 됨 — **단, 해당 데이터가 HF에 업로드 완료된 것만 지울 것.**

### 확인 먼저

```bash
df -h          # 디스크 사용량 전체
du -sh data/*  # 각 스테이지별 용량
```

### 지우는 순서 (안전한 순서)

#### 1) Raw 데이터 삭제 (Stage 0 출력)

정규화(Stage 0.5)까지 완료된 데이터셋의 raw 파일 삭제:

```bash
# 특정 데이터셋만
rm -rf data/raw/데이터셋_이름/

# 완료 확인 후 전체 삭제
rm -rf data/raw/
```

> `data/raw_meta/데이터셋.json` 의 `status: completed` 인 것만 삭제할 것

#### 2) Normalized 데이터 삭제 (Stage 0.5 출력)

Stage 1 필터링까지 완료된 데이터:

```bash
rm -rf data/normalized/데이터셋_이름/
```

#### 3) Middle 데이터 삭제 (Stage 1 출력)

Stage 2가 완료되거나 HF에 업로드된 데이터:

```bash
rm -rf data/middle/데이터셋_이름/
```

#### 4) Stage2 버킷 삭제

Stage2 shard가 완성되고 HF 업로드까지 완료된 경우:

```bash
rm -rf data/stage2/buckets/
rm -rf data/stage2/shards/
```

#### HF 업로드 후 raw 삭제 자동화

`data/raw_meta/데이터셋.json` 에서 `status: uploaded` 인 데이터셋은 이미 처리 완료 → raw 삭제 가능.

---

## 11. 오류 난 데이터셋 체크포인트 지우는 방법

파이프라인이 특정 데이터셋에서 오류가 나서 stuck 되거나, 처음부터 다시 처리하고 싶을 때.

> **가장 중요한 케이스**: 데이터셋이 정상적으로 완주(`status: done`)된 경우.
> 이때는 각 스테이지의 **세이브포인트가 done으로 잠겨 있어서** 단순히 출력 파일을 지워도 재실행되지 않는다.
> 세이브포인트 파일에서 해당 데이터셋 항목을 직접 제거해야 한다.

각 스테이지별 "done 잠금" 위치:

| 스테이지 | done 잠금 파일 | 잠금 형태 |
|---------|--------------|---------|
| Stage 0 | `data/raw_meta/{dataset}.json` | `"status": "completed"` |
| Stage 0.5 | `checkpoint/download_checkpoint/download_checkpoint.json` | `"status": "done"` |
| Stage 1 | `checkpoint/savepoint/stage1_savepoint.json` | `"status": "done"` |
| Stage 2 | `checkpoint/pipeline_progress.json` | `"stage2": "done"` |

---

### Stage 0 (다운로드) 재시작

```bash
# done 잠금 해제 (완주 케이스) + 메타데이터 삭제
rm data/raw_meta/데이터셋_이름.json

# raw 파일도 지우려면
rm -rf data/raw/데이터셋_이름/
```

### Stage 0.5 (정규화) 재시작

```bash
# done 잠금 해제 — download_checkpoint에서 해당 데이터셋 항목 제거
python3 -c "
import json; p='checkpoint/download_checkpoint/download_checkpoint.json'
d=json.load(open(p)); d.pop('데이터셋_이름', None)
json.dump(d, open(p,'w'), indent=2)
"

# 정규화 메타 + 출력 파일 삭제
rm data/normalized_meta/데이터셋_이름.jsonl
rm -f data/normalized/데이터셋_이름.jsonl
```

### Stage 1 (필터링) 재시작

```bash
# done 잠금 해제 — stage1_savepoint에서 해당 데이터셋 항목 제거
python3 -c "
import json; p='checkpoint/savepoint/stage1_savepoint.json'
d=json.load(open(p)); d.pop('데이터셋_이름', None)
json.dump(d, open(p,'w'), indent=2)
"

# Stage1 리포트 + Middle 출력 삭제
rm -f evidence/reports/stage1_reports/데이터셋_이름.json
rm -rf data/middle/데이터셋_이름/
```

### Stage 2 (중복제거) 재시작

Stage 2는 전체 데이터셋을 합쳐서 처리하므로 특정 데이터셋만 재처리 불가 — 전체 재실행 필요.

```bash
# 전체 Stage2 처음부터 다시
rm -rf data/stage2/buckets/
rm -f checkpoint/stage2_checkpoint/*.ckpt
rm -f data/stage2/buckets/routing_done.flag
rm -f data/stage2/buckets/clearing_done.flag
rm -rf data/stage2/shards/
```

### 전체 파이프라인 진행 상태 초기화

```bash
# 파이프라인 전체 진행 기록
rm checkpoint/pipeline_progress.json
```

> ⚠️ 이걸 지우면 어떤 데이터셋이 어느 스테이지까지 완료됐는지 기록이 사라짐.
> 지우고 재실행하면 완료된 스테이지도 다시 실행할 수 있음 (출력 파일이 있으면 대부분 스킵되지만 주의).

---

### 대형 데이터셋 추가 수집 방법 (FineWeb, CC 등)

이미 완주한 대형 데이터셋에서 **더 많은 데이터를 추가로 수집**하고 싶을 때의 절차.

> ⚠️ **처음부터 재처리하면 안 된다.** 이미 normalized된 문서와 중복이 생긴다.
> 각 스테이지 세이브포인트의 인덱스는 유지하고 `status`만 `done → running`으로 바꿔서
> 이전에 멈춘 지점 이후부터 이어서 처리하게 해야 한다.

#### 절차

```bash
DATASET="fineweb_edu"   # datasets.yaml 키 이름 (슬래시 있으면 언더바로 변환)

# 1. pipeline_config.yaml 에서 max_size_bytes 늘리기 (더 많은 파일 다운로드)
#    datasets.yaml 에서 해당 데이터셋 target_tokens 늘리기
#    → 이 두 설정을 먼저 수정한 뒤 아래 진행

# 2. 다운로드 메타 — status 리셋 + total_samples 초기화
#    (completed 상태면 다운로더가 스킵하고, total_samples 구값이면 normalizer가 즉시 done 처리함)
python3 -c "
import json
p = 'data/raw_meta/${DATASET}.json'
d = json.load(open(p))
d['status'] = 'partial'
d['total_samples'] = 0
json.dump(d, open(p, 'w'), indent=2)
print('raw_meta: reset')
"

# 3. 정규화 세이브포인트 — done → running (인덱스는 유지)
python3 -c "
import json
p = 'checkpoint/download_checkpoint/download_checkpoint.json'
d = json.load(open(p))
if '${DATASET}' in d:
    d['${DATASET}']['status'] = 'running'
json.dump(d, open(p, 'w'), indent=2)
print('download_checkpoint: done → running')
"

# 4. Stage1 세이브포인트 — done → running (인덱스는 유지)
python3 -c "
import json
p = 'checkpoint/savepoint/stage1_savepoint.json'
d = json.load(open(p))
if '${DATASET}' in d:
    d['${DATASET}']['status'] = 'running'
json.dump(d, open(p, 'w'), indent=2)
print('stage1_savepoint: done → running')
"

# 5. 글로벌 파이프라인 진행 기록에서 해당 데이터셋 제거
python3 -c "
import json
p = 'checkpoint/pipeline_progress.json'
d = json.load(open(p))
d.pop('${DATASET}', None)
json.dump(d, open(p, 'w'), indent=2)
print('pipeline_progress: removed')
"

# 6. 파이프라인 재실행
python run_pipeline.py
```

> Stage 2 체크포인트는 건드리지 않는다. Stage 2는 middle/ 출력을 기준으로 처리하며
> 새로 추가된 분량만 이어서 처리된다.

---

## 12. 자주 나오는 오류와 해결법

### [미해결] Stage 2 워커 간헐적 사망

**증상:** Stage 2 실행 중 특정 버킷 처리가 무한히 진행되지 않고 같은 로그가 반복 출력됨.

**원인:** 멀티프로세스 버킷 워커 중 하나가 조용히 죽는 것으로 추정되나 정확한 원인 미파악. 재현 조건도 불명확하여 코드 수준에서 수정하지 못함.

**임시 해결책 — 자동 재시작 모니터 스크립트 추가:**

로그에서 타임스탬프를 제외한 내용이 10분 이상 동일하면 파이프라인을 자동 재시작하는 watchdog 스크립트를 만들면 된다. Stage 2 체크포인트가 있어서 재시작해도 완료된 버킷은 스킵되므로 재시작 오버헤드는 크지 않다.

> **임시방편임.** 워커가 죽을 때마다 버킷 처리 시간이 2배 이상 늘어나는 건 그대로다.
> 근본 원인(워커 사망 이유)을 찾아 `module/stage2/bucket_worker.py` 또는 `paralized_pipeline2.py`를 수정하는 것이 필요하다.

### 401 Client Error — HF 업로드 실패

```
401 Client Error: Invalid username or password.
```

**원인:** HuggingFace 토큰 만료
**해결:**
1. [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens) 에서 새 토큰 발급 (Write 권한)
2. `.env` 의 `HF_TOKEN=` 값 교체
3. 업로드 재실행 (`--resume` 옵션으로 이어서 가능)

### 다운로드 진행률이 0/N 에서 안 올라감

**원인:** 데이터셋 파일이 `.jsonl` 형식인데 카운터가 못 읽는 경우
**확인:** `data/raw/데이터셋_이름/` 폴더에 파일이 쌓이고 있으면 정상
이미 수정됨 (`run_rawdownloader.py`에 `.jsonl` 추가).

### OSError: No space left on device

디스크 꽉 참. [10번 항목](#10-디스크-용량이-찼을-때) 참고해서 불필요한 raw/normalized 데이터 정리.

### KeyboardInterrupt 후 재실행

모든 스테이지가 resume 지원. 그냥 다시 실행하면 됨:
```bash
python run_pipeline.py
```

### AIHub 다운로드 인증 오류

```bash
# aihubshell 재로그인
./aihubshell -n 로그인
```

`.env`의 `AIHUB_ID`, `AIHUB_API_KEY` 확인.

---

## 참고

- HuggingFace 데이터셋 레포: [mkd-chanwoo/keural-datasets](https://huggingface.co/datasets/mkd-chanwoo/keural-datasets)
- 데이터셋 목록 전체: `config/datasets.yaml`
- 전역 설정(토큰 목표, 필터 임계값): `config/pipeline_config.yaml`
- 영문 기술 문서: `README.md`