# run_normalizer2.py

## 역할

`data/raw/`의 원본 파일(parquet/json/jsonl)을 읽어 표준 JSONL 스키마로 변환해 `data/normalized/`에 저장합니다.
QuotaController를 참조해 이미 목표 토큰에 도달한 domain은 스킵합니다.

## 핵심 함수

### `run_normalizer(quota)`
메인 정규화 루프입니다.

1. `SourceManager`로 소스 목록 로드
2. 소스별로 quota 체크 → full이면 스킵
3. `data/raw_meta/{name}.json`에서 `total_samples` 확인 (없으면 직접 카운트 후 저장)
4. `DownloadCheckpoint`로 이전 진행 인덱스 복원 (resume 지원)
5. `load_raw_samples()`로 스트리밍 읽기 → doc 생성 → JSONL 쓰기
6. 10,000 doc마다 체크포인트 저장 + metadata 기록

### `load_raw_samples(raw_dir)`
제너레이터 함수. `.json`, `.jsonl`, `.parquet` 파일을 자동 감지해 `(sample, file_path)` 쌍으로 yield합니다.

파일 순서는 `sort()`로 결정론적으로 고정됩니다 (체크포인트 재현성).

### `count_total_samples(raw_dir)`
전체 샘플 수를 카운트합니다.
- parquet: `pq.ParquetFile(path).metadata.num_rows` (파일 전체 로드 없이 빠름)
- json/jsonl: 라인 카운트

## 데이터 흐름

```
data/raw/{safe_name}/
    → load_raw_samples() 스트리밍
    → text = sample[source["field"]]   ← field명은 datasets.yaml에서 지정
    → doc 생성 (doc_id, domain, language, text, url, license 등)
    → data/normalized/{safe_name}.jsonl
    → data/normalized_meta/{safe_name}.jsonl  ← 10K doc마다 stats 기록
```

## 출력 doc 스키마

```json
{
  "doc_id": "source_name_0000000001",
  "source_name": "dataset/name",
  "domain": "korean",
  "language": "ko",
  "text": "...",
  "url": "https://...",
  "license": "CC0",
  "source_file": "data/raw/.../file.parquet",
  "source_index": 12345,
  "timestamp": "2026-03-24T10:00:00+09:00",
  "processing_version": "v2"
}
```

## 체크포인트

- 10,000 doc마다 `DownloadCheckpoint.save(name, index, status="running")`
- 완료 시 `status: done`, 중단 시 `status: partial`
- 재실행 시 `checkpoint.is_done(name)` 이면 스킵, 아니면 저장된 index부터 재개
- append 모드(`"a"`)로 출력 파일에 이어씀
