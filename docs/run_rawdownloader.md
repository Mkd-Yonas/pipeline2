# run_rawdownloader.py

## 역할

`config/datasets.yaml`에 정의된 데이터셋을 HuggingFace에서 다운로드해 `data/raw/`에 저장합니다.

## 핵심 함수

### `run_raw_downloader()`
메인 다운로드 루프입니다.

1. `datasets.yaml` 로드
2. 소스별로 순회
3. `data/raw_meta/{name}.json` 확인 → `status: completed`이면 스킵 (resume 지원)
4. `snapshot_download()` 호출 — HuggingFace repo 전체 다운로드
5. 완료 후 metadata 업데이트 → `status: completed`, `ready_for_pipeline: true`
6. 다운로드 완료 후 `data/hf_cache/` 삭제

### `monitor_progress(repo_id, save_path, stop_event)`
별도 스레드에서 실행되며 5초마다 진행상황을 출력합니다.

- HF repo의 전체 파일 수를 `list_repo_files()`로 가져옴
- `data/raw/{name}/` 내 `.parquet` / `.json` 파일 수를 카운트
- `{현재}/{전체} ({%}) | {files/sec} | elapsed {시:분:초}` 형태로 출력

## 데이터 흐름

```
config/datasets.yaml
    → snapshot_download()
    → data/raw/{safe_name}/          ← 원본 파일 (parquet, json, jsonl)
    → data/raw_meta/{safe_name}.json ← 다운로드 메타 (status, size, file_count 등)
```

## 주의사항

- `Ctrl+C` 인터럽트 시 현재 소스를 `status: partial`로 저장하고 **루프 전체 종료** (`break`)
- 재실행하면 `status: completed`인 소스는 자동 스킵, `partial`이면 재다운로드
- `snapshot_download`는 파일 단위로 resume됨 (HF 캐시 기반)
- `HF_HOME = data/hf_cache`로 캐시 경로 격리, 완료 후 삭제

## 메타데이터 스키마

```json
{
  "dataset": "source_name",
  "hf_name": "repo/name",
  "status": "completed | partial",
  "ready_for_pipeline": true,
  "download_path": "data/raw/source_name",
  "total_size_bytes": 12345678,
  "file_count": 42,
  "timestamp_start": "2026-03-24T10:00:00+09:00",
  "timestamp_end": "2026-03-24T10:30:00+09:00"
}
```
