# paralized_pipeline2.py (Stage 2)

## 역할

`data/middle/`의 doc들을 dedup + 토큰 카운트 + shard 분할해 `data/stage2/shards/`에 저장합니다.
3단계로 구성됩니다: Routing → Bucket Parallel 처리 → Quota 집계

---

## Step 1 — Routing (`run_routing`)

doc_id 기반으로 doc을 256개 bucket 파일에 분산합니다.

```
data/middle/**/*.jsonl
    → doc_id 해시 → bucket_N 결정 (Router)
    → data/stage2/buckets/bucket_N.jsonl
```

- `Stage2Checkpoint`로 파일/라인 단위 resume 지원 (100 doc마다 저장)
- tqdm으로 파일 수 기준 진행률 표시

**왜 bucket으로 분산하는가?**
전체 데이터를 한 번에 메모리에 올릴 수 없으므로, ID 기반으로 동일 ID가 항상 같은 bucket에 모이게 해서 bucket 내에서 dedup이 완결되도록 합니다.

---

## Step 2 — Bucket Parallel (`run_bucket_stage`)

256개 bucket을 32 worker 프로세스로 병렬 처리합니다.

```
data/stage2/buckets/bucket_N.jsonl (256개)
    → mp.Pool(32) imap_unordered
    → process_bucket() 각각 독립 실행
    → data/stage2/shards/{domain}/shard_N.jsonl
```

### `process_bucket()` 내부 처리 순서

| 순서 | 처리 | 탈락 통계 키 |
|---|---|---|
| 1 | ID dedup (`seen_ids` set) | `id_dup` |
| 2 | Exact dedup (SHA-256) | `exact_dup` |
| 3 | Near dedup (MinHash LSH) | `near_dup` |
| 4 | 토큰 카운트 (`TokenCounter`) | — |
| 5 | Audit 검증 (`Auditor`) | `audit_fail` |
| 6 | domain별 shard 파일에 쓰기 | — |

**Shard 분할**: 50,000 doc마다 새 shard 파일 생성 (`shard_0.jsonl`, `shard_1.jsonl`, ...)

### 모니터링 스레드

별도 thread에서 5초마다 전체 진행률을 출력합니다:
```
[2026-03-24 15:30:00][STAGE2] 45.31% (116/256) | 2.87 buckets/sec
```
`stage2_progress.txt`에 bucket 완료 시마다 라인 추가 → 라인 수 = 완료된 bucket 수

---

## Step 3 — Quota 집계 (`run_quota`)

bucket 처리 결과의 domain별 토큰 수를 합산해 `QuotaController`를 업데이트합니다.
`quota.is_all_full()` 기준으로 파이프라인 루프 종료 여부를 결정합니다.

---

## 데이터 흐름 전체

```
data/middle/**/*.jsonl
    ↓ routing
data/stage2/buckets/bucket_N.jsonl (256개)
    ↓ 32 worker 병렬 dedup + token count
data/stage2/shards/{domain}/shard_N.jsonl   ← 최종 학습 데이터
data/metadata/document_meta_{pid}.jsonl     ← 모든 doc 처리 결과
reports/stage2/stage2_report.jsonl          ← stats + token 집계
reports/audit/dataset_audit.json            ← 전체 제거율 리포트
```

## 출력 리포트 스키마

### `dataset_audit.json`
```json
{
  "total_input": 5000000,
  "final_docs": 3800000,
  "removed_docs": 1200000,
  "removal_ratio": 0.24
}
```

### `stage2_report.jsonl` (라운드마다 append)
```json
{
  "timestamp": "2026-03-24 15:30:00",
  "summary": {"input": 5000000, "id_dup": 50000, "exact_dup": 300000, "near_dup": 800000, "audit_fail": 50000, "final": 3800000},
  "domain_tokens": {"korean": 12345678900, "english": 23456789000},
  "dataset_tokens": {"dataset_name": 1234567890}
}
```
