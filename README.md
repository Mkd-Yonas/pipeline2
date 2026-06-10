# Keural Dataset Pipeline v2

LLM 사전학습용 데이터 전처리 파이프라인. 다국어(한국어/영어) 및 코드/과학 도메인 데이터를 수집, 정규화, 필터링, 중복제거 후 shard 단위로 출력한다.

---

## 전체 흐름

```
[Stage 0] 원본 다운로드
    ↓
[Phase 1] Raw → Normalize → Bucket 분배  (파일 단위 병렬)
    ↓
[Phase 2] Bucket → Filter → Dedup → Shard 출력  (버킷 단위 병렬)
```

데이터셋 단위로 순차 처리. 즉 dataset_A의 Phase 1이 완전히 끝난 후 Phase 2 시작, 그 후 dataset_B로 넘어간다. 이유: 단일 스토리지 환경에서 동시 I/O 부하 최소화.

---

## 실행 방법

```bash
# 전체 파이프라인 (모든 데이터셋)
python run_pipeline.py

# 특정 데이터셋만
python run_pipeline.py --dataset fineweb

# 다운로드 스킵 (이미 raw 있으면)
python run_pipeline.py --skip-download

# Phase 1만 단독 실행
python main_pipeline/phase1_pipeline.py --dataset fineweb

# Phase 2만 단독 실행
python main_pipeline/phase2_pipeline.py --dataset fineweb

# 현황 리포트
python scripts/daily_report.py
```

---

## Stage 0: 원본 데이터 다운로드

| 파일 | 역할 |
|------|------|
| `main_pipeline/run_rawdownloader.py` | HuggingFace 데이터셋 다운로드 |
| `main_pipeline/run_rawdownloader_aihub.py` | AIHub 데이터셋 다운로드 |

- 데이터셋 목록 및 설정: `config/datasets.yaml`
- 다운로드된 원본 위치: `data/stage0/raw/{dataset_name}/`
- 다운로드 메타 기록: `data/stage0/raw_meta/{dataset_name}.json`
- 지원 형식: `.json`, `.jsonl`, `.json.gz`, `.jsonl.gz`, `.zst`, `.xz`, `.tar`, `.tar.gz`, `.tar.bz2`, `.tar.zst`, `.parquet`, `.arrow`, `.txt`

---

## Phase 1: Raw → Normalize → Bucket

### 목적

원본 파일에서 doc을 읽어 정규화하고, MinHash 기반 버킷에 분배한다. 비슷한 문서는 같은 버킷에 모이도록 설계되어 Phase 2 near-dedup 비용을 버킷 내로 제한한다.

### 병렬 구조

```
오케스트레이터 (run_phase1)
  ├─ BucketWriter 프로세스 (1개)  ← 모든 버킷 파일 쓰기 담당
  ├─ Worker 프로세스 1  (파일 chunk)
  ├─ Worker 프로세스 2  (파일 chunk)
  └─ Worker 프로세스 N  (파일 chunk)
          │
          └─→ mp.Queue(maxsize=5000) ─→ BucketWriter
```

- Worker들이 큐에 넣고, BucketWriter가 꺼내서 파일에 씀
- `mp.Queue(maxsize=5000)`: 큐가 가득 차면 Worker가 자동 블로킹 → 백프레셔 역할
- BucketWriter가 먼저 시작되고 Worker가 나중에 시작됨 (받는 쪽 먼저 준비)
- 워커 수: `config/pipeline_config.yaml`의 `v2.num_workers_phase1`

### MinHash 버킷 할당

**파일**: `module/v2/normalizer_v2.py`

1. 텍스트 앞 2000자에서 3-gram word shingle 추출
2. 128개 random permutation 함수 `h(x) = (a*x + b) mod PRIME` 적용
3. 각 permutation에서 모든 shingle의 최솟값 → 128차원 signature 생성
4. 첫 band (sig[:8]) 를 SHA-256으로 묶어 해시 → `% num_buckets` = bucket_id

```
비슷한 문서 A, B → shingle 집합 유사 → sig[:8] 일치 확률 높음 → 같은 버킷
```

- `num_buckets`: `config/pipeline_config.yaml`의 `v2.num_buckets` (기본 32)
- `minhash_num_perm`: `v2.minhash_num_perm` (기본 128)

### 출력 형식

버킷 파일 위치: `data/v2/buckets/{dataset_name}/bucket_{N}.jsonl`

각 줄은 정규화된 doc 1개 (JSONL):
```json
{"id": "sha256_16hex", "text": "정규화된 텍스트", "dataset": "fineweb", "domain": "english", "url": "https://..."}
```

- `id`: `sha256(dataset::text[:500])` 앞 16자리
- `url` 필드: 원본에 url 있는 경우만 포함

### 파일 완료 신호 흐름

```
Worker: for loop 끝 → result_queue.put((None, None, file_path))
BucketWriter: None 감지 → result_queue.put(("FILE_DONE", file_path, count))
오케스트레이터: FILE_DONE 수신 → ckpt.mark_file_done(file_path, count)
```

---

## Phase 2: Bucket → Filter → Dedup → Shard

### 목적

Phase 1이 생성한 버킷 파일을 병렬로 처리. 각 버킷에서 필터링 → 중복제거 → shard 출력.

### 병렬 구조

```
Phase2Supervisor
  ├─ Worker 프로세스 (bucket_0)
  ├─ Worker 프로세스 (bucket_1)
  └─ Worker 프로세스 (bucket_N)  ← num_workers_phase2 슬롯 유지
```

- Supervisor가 `check_interval`초마다 `is_alive()` 체크
- 워커 사망 → checkpoint offset에서 자동 재시작
- `max_restarts` 초과 시 해당 버킷 failed 목록에 기록 후 계속 진행

### 처리 순서 (버킷 하나당)

```
1. Quality Filter   → 글자 수 범위 (min_chars=200, max_chars=1,000,000)
2. Language Filter  → fastText 1차, langdetect 폴백 (confidence ≥ 0.75)
3. Toxicity Filter  → 유해 콘텐츠 제거  [code 도메인 면제]
4. Exact Dedup      → doc_id (SHA-256) 기반 완전 중복 제거
5. Near Dedup       → MinHash 기반 유사 중복 제거 (threshold=0.85)
6. Token Count      → keural_tokenizer로 토큰 수 계산
7. Audit            → 최종 형식 검증
8. Shard 출력       → domain별 shard 파일에 append
```

> **설계 이유**: Filter → Dedup 순서. Dedup 비용은 O(n)이므로 Filter로 먼저 줄이면 Dedup 대상이 줄어 전체 비용이 낮아짐.

### 출력 형식

Shard 파일 위치: `data/v2/shards/{domain}/{dataset}_bucket{N}_shard{M}.jsonl`

각 줄:
```json
{"id": "...", "text": "...", "dataset": "fineweb", "domain": "english", "tokens_count": 512, "char_count": 2048, "url": "..."}
```

- 최대 5,000,000 doc/shard (`MAX_DOCS_PER_SHARD`)
- domain별로 별도 디렉토리: `english/`, `korean/`, `code/`, `science/`

---

## 체크포인트 시스템

### Phase 1 체크포인트

**파일**: `checkpoint/v2/phase1/{dataset}.json`

```json
{
  "done_files": ["data/stage0/raw/fineweb/part-00001.parquet", "..."],
  "total_written": 1234567,
  "file_offsets": {
    "data/stage0/raw/fineweb/part-00050.parquet": 45000
  }
}
```

| 필드 | 의미 |
|------|------|
| `done_files` | 완전히 처리 완료된 파일 목록. 재시작 시 스킵. |
| `total_written` | 누적 쓴 doc 수 |
| `file_offsets` | 미완료 파일의 현재 진행 위치 (BucketWriter가 실제로 쓴 doc 수 기준) |

**파일 내 Resume 방식**:
- BucketWriter가 특정 파일에 대해 10,000 doc 쓸 때마다 `FILE_PROGRESS` 신호 전송
- 오케스트레이터가 수신 → `file_offsets[file_path] = count` 저장
- 재시작 시 해당 파일을 처음부터 읽되 `file_offsets` 위치까지 스킵
- 마지막 체크포인트 ~ 크래시 사이 최대 10,000 doc 누락 가능 (허용 범위)
- 파일 완료 시 `file_offsets`에서 해당 파일 제거

### Phase 2 체크포인트

**파일**: `checkpoint/v2/phase2/{dataset}_bucket_{N}.ckpt`

```json
{
  "offset": 45000,
  "stats": {"input": 45000, "quality_fail": 1200, "final": 38000, "...": 0},
  "domain_tokens": {"english": 19500000},
  "dataset_tokens": {"fineweb": 19500000}
}
```

**결과 파일**: `checkpoint/v2/results/{dataset}_bucket_{N}.result.json`
- `done: true` 포함. Supervisor가 완료 판단에 사용.

**Resume 방식**: 워커 시작 시 `offset` 읽어서 해당 줄부터 처리. 1,000줄마다 offset 갱신.

### 전체 진행 상태

**파일**: `checkpoint/v2/pipeline_progress.json`

```json
{
  "fineweb": {"phase1_done": true, "phase2_done": false, "phase1_status": "done"},
  "falcon-refinedweb": {"phase1_done": false}
}
```

---

## 설정 파일

### `config/pipeline_config.yaml`

```yaml
v2:
  num_buckets:        32     # 버킷 수. 많을수록 dedup 정밀 but 파일 수 증가
  minhash_num_perm:   128    # MinHash permutation 수. 많을수록 정밀, 느림
  num_workers_phase1: 4      # Phase 1 워커 수 (파일 단위 병렬)
  num_workers_phase2: 8      # Phase 2 워커 수 (버킷 단위 병렬)
  max_restarts:       3      # 워커 사망 시 최대 재시작 횟수
  check_interval:     10     # Supervisor 헬스체크 주기 (초)

toxicity_filter:
  exempt_domains: [code]     # 독성 필터 면제 도메인
```

### `config/datasets.yaml`

각 데이터셋 항목:
```yaml
fineweb:
  hf_name: HuggingFaceFW/fineweb  # HuggingFace repo ID
  field: text                      # 텍스트 필드명
  domain: english                  # english / korean / code / science
  language: en
  target_tokens: 80000000000       # 목표 토큰 수 (raw 기준, dedup 전)
  type: hugg                       # hugg | aihub
```

---

## 디렉토리 구조

```
pipeline2/
├── config/
│   ├── datasets.yaml          # 데이터셋 목록 및 설정
│   ├── pipeline_config.yaml   # 파이프라인 파라미터
│   └── ai_hub.yaml            # AIHub 인증 설정
├── main_pipeline/
│   ├── run_rawdownloader.py       # HuggingFace 다운로드
│   ├── run_rawdownloader_aihub.py # AIHub 다운로드
│   ├── phase1_pipeline.py         # Phase 1 단독 실행 진입점
│   ├── phase2_pipeline.py         # Phase 2 단독 실행 진입점
│   └── pipeline_v2.py             # Phase 1 + Phase 2 순차 실행
├── module/
│   ├── core/
│   │   ├── quality_filter.py      # 글자 수 기반 품질 필터
│   │   ├── language_filter.py     # fastText + langdetect 언어 필터
│   │   └── toxicity_filter.py     # 유해 콘텐츠 필터
│   ├── stage2/
│   │   ├── deduplicator.py        # Exact + Near dedup
│   │   ├── auditor.py             # 최종 형식 검증
│   │   ├── tokenizer_counter.py   # 토큰 카운터
│   │   └── writer.py              # Shard 파일 쓰기
│   └── v2/
│       ├── raw_loader.py          # 원본 파일 읽기 (다형식 지원)
│       ├── normalizer_v2.py       # 정규화 + MinHash 버킷 할당
│       ├── phase1.py              # Phase 1 병렬 처리 로직
│       ├── phase2.py              # Phase 2 Supervisor + Worker
│       └── checkpoint_v2.py       # Phase 1/2 체크포인트 관리
├── scripts/
│   ├── daily_report.py        # 전체 진행 현황 출력
│   ├── random_sampler.py      # HF repo에서 랜덤 100MB 샘플링
│   ├── upload_sample_to_hf.py # 샘플을 HF에 업로드
│   └── check.py               # 빠른 상태 체크
├── data/                      # 데이터 (git 제외)
│   ├── stage0/raw/            # 원본 다운로드 위치
│   ├── v2/buckets/            # Phase 1 출력 (Phase 2 완료 후 삭제 가능)
│   └── v2/shards/             # Phase 2 최종 출력
├── checkpoint/v2/             # 체크포인트 파일들
│   ├── phase1/
│   ├── phase2/
│   └── results/
└── run_pipeline.py            # 메인 진입점
```

---

## 도메인 토큰 목표

| 도메인 | 목표 |
|--------|------|
| english | 175B tokens |
| korean  | 175B tokens |
| code    | 100B tokens |
| science | 75B tokens  |
| **합계** | **500B tokens** |

---

## 주요 파일 읽기 순서 (코드 이해 시)

1. `config/pipeline_config.yaml` — 전체 파라미터 파악
2. `config/datasets.yaml` — 어떤 데이터셋 처리하는지 파악
3. `run_pipeline.py` — 전체 실행 흐름 파악
4. `module/v2/normalizer_v2.py` — 정규화 + 버킷 할당 이해
5. `module/v2/phase1.py` — Phase 1 병렬 구조 이해
6. `module/v2/checkpoint_v2.py` — 체크포인트 구조 이해
7. `module/v2/phase2.py` — Phase 2 Supervisor 이해
