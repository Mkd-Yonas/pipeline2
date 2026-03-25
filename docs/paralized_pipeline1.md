# paralized_pipeline1.py (Stage 1)

## 역할

`data/normalized/`의 JSONL 파일을 멀티프로세싱으로 처리합니다.
각 doc에 대해 정규화 → 품질 필터 → 언어 필터 → 독성 필터를 순차 적용하고, 통과한 doc을 `data/middle/`에 저장합니다.

## 병렬화 구조

```
main thread (producer)
    │
    ├── mp.Queue (maxsize=1000)
    │
    └── 40개 Worker 프로세스 (NUM_WORKERS=40)
            각 worker: queue에서 doc 꺼내서 필터링 → 자기 파일에 쓰기
            worker_{id}.jsonl (data/middle/{domain}/{dataset_name}/)
```

**Producer-Consumer 패턴**: main thread가 JSONL을 읽어 queue에 넣고, 40개 worker가 동시에 처리합니다.

## 필터 파이프라인 (worker 내부, 순서대로)

| 순서 | 필터 | 탈락 통계 키 | 비고 |
|---|---|---|---|
| 1 | text 필드 존재 여부 | `non_text` | None이면 바로 탈락 |
| 2 | `normalize_text()` | `norm_fail` | 텍스트 정규화 실패 |
| 3 | `QualityFilter` | `quality` | min_chars ~ max_chars 체크 |
| 4 | `LanguageFilter` (fastText) | `lang_low` | confidence < 0.75 탈락, code domain 제외 |
| 5 | `ToxicFilter` | `toxic` | badword → toxicity_filter 2단계 |

통과 시 MD5 해시로 `doc_id` 생성 후 저장합니다.

## 토큰 추정 및 목표 도달 감지

```python
tokens_est = len(text) // 3   # 글자 수 / 3 = 토큰 추정값
```

`stats["tokens_est"]`가 `target_tokens`에 도달하면 해당 소스 처리를 중단합니다.

## 진행 출력 (10,000 doc마다)

```
[dataset_name] progress=45.23% saved=45000 speed=1234.56 docs/sec
[dataset_name] 45.23% | 12,345,678/27,000,000 tokens | 56,789 tok/sec | ETA 2.34h | Finish 2026-03-24 18:30:00 (KST)
```

## 데이터 흐름

```
data/normalized/{safe_name}.jsonl
    → 40 worker 병렬 처리
    → data/middle/{domain}/{dataset_name}/worker_{id}.jsonl   ← 필터 통과 doc
    → data/metadata/pipeline1/worker_{id}.jsonl               ← 모든 doc 처리 결과 메타
    → reports/stage1_reports/{safe_name}.json                  ← 스테이지 리포트
```

## 출력 doc 스키마

```json
{
  "dataset": "source_name",
  "id": "md5_hash",
  "domain": "korean",
  "text": "정규화된 텍스트",
  "timestamp": "2026-03-24 10:00:00"
}
```

## 체크포인트

- `Savepoint`가 10,000 doc마다 `{"index": i, "stats": stats}` 저장
- 재실행 시 저장된 index부터 재개
- worker 종료 신호: queue에 `None` 전송 (worker 수만큼)
- `result_queue`의 `_done` 신호로 모든 worker 완료 확인
