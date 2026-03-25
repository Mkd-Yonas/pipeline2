# Pipeline Overview

## 전체 흐름

```
run_pipeline.py
│
├── Stage 0   run_rawdownloader.py     HuggingFace → data/raw/
│
└── LOOP (MAX_ROUNDS 회 반복)
    ├── Stage 0.5  run_normalizer2.py  data/raw/ → data/normalized/
    ├── Stage 1    paralized_pipeline1.py  data/normalized/ → data/middle/
    └── Stage 2    paralized_pipeline2.py  data/middle/ → data/stage2/shards/
```

## 체크포인트 구조

| 체크포인트 | 담당 | 저장 위치 |
|---|---|---|
| `GlobalCheckpoint` | 전체 라운드/스테이지 | `savepoint/global_checkpoint.json` |
| `DownloadCheckpoint` | 정규화 진행 인덱스 | `savepoint/` |
| `Savepoint` | Stage1 진행 인덱스+stats | `savepoint/stage1_savepoint.json` |
| `Stage2Checkpoint` | Stage2 routing 진행 | `stage2_checkpoint/stage2_checkpoint.json` |

## 로그 저장

모든 stdout/stderr은 `Tee` 클래스로 터미널과 파일 동시 출력됩니다.

| 스테이지 | 로그 위치 |
|---|---|
| Stage 0 | `logs/downloader/log_{timestamp}.txt` |
| Stage 0.5 | `logs/normalizer/log_{timestamp}.txt` |
| Stage 1 | `logs/stage1/log_{timestamp}.txt` |
| Stage 2 | `logs/stage2/log_{timestamp}.txt` |

## Quota 흐름

```
pipeline_config.yaml["domains"]
    → QuotaController 초기화
    → GlobalCheckpoint에서 이전 상태 복원
    → Stage1에서 소비 (domain 단위 is_full 체크)
    → Stage2에서 집계 후 갱신
    → quota.is_all_full() == True 이면 루프 종료
```
