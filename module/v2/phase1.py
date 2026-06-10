"""
Phase 1: Raw → Normalize → Bucket

전략:
  - 데이터셋의 raw 파일 목록을 num_workers 개 워커에 균등 분배
  - 각 워커: 파일 읽기 → normalize_and_bucket → 결과를 result_queue로 전달
  - 단일 BucketWriter 프로세스: result_queue 수신 → bucket 파일에 append
  - 파일 단위 체크포인트: 파일 하나 완료 시 done_files에 추가
  - 파일 내 offset 체크포인트: PROGRESS_EVERY doc마다 file_offsets 저장
  - 재시작 시: done_files 스킵, 미완료 파일은 offset부터 재처리
"""

import json
import multiprocessing as mp
import os
from datetime import datetime, timezone, timedelta

from module.v2.checkpoint_v2 import Phase1Checkpoint
from module.v2.normalizer_v2 import normalize_and_bucket
from module.v2.raw_loader import list_raw_files, iter_raw_files

KST = timezone(timedelta(hours=9))
BUCKET_DIR = "data/v2/buckets"
PROGRESS_EVERY = 10_000  # BucketWriter가 FILE_PROGRESS 신호 보내는 주기 (doc 수)


# ── BucketWriter 프로세스 ──────────────────────────────────────────────────────
def _bucket_writer(result_queue, dataset_name, num_buckets):
    """
    result_queue로부터 (normalized_doc, bucket_id, file_path) 또는 sentinel 수신.
    bucket 파일에 append 방식으로 기록.
    파일 완료 신호(None, None, file_path)를 받으면 written count 반환.
    """
    bucket_dir = os.path.join(BUCKET_DIR, dataset_name)
    os.makedirs(bucket_dir, exist_ok=True)

    # bucket 파일 핸들 (lazy open)
    handles = {}

    def get_handle(bucket_id):
        if bucket_id not in handles:
            path = os.path.join(bucket_dir, f"bucket_{bucket_id}.jsonl")
            handles[bucket_id] = open(path, "a", encoding="utf-8")
        return handles[bucket_id]

    file_counts = {}  # file_path → written count

    while True:
        item = result_queue.get()

        if item == "STOP":
            break

        doc, bucket_id, file_path = item

        if doc is None:
            # 파일 완료 신호 → 체크포인트 기록 요청
            result_queue.put(("FILE_DONE", file_path, file_counts.get(file_path, 0)))
            file_counts.pop(file_path, None)
            continue

        line = json.dumps(doc, ensure_ascii=False) + "\n"
        get_handle(bucket_id).write(line)
        file_counts[file_path] = file_counts.get(file_path, 0) + 1

        # 주기적 flush
        if sum(file_counts.values()) % 5000 == 0:
            for h in handles.values():
                h.flush()

        # 파일 내 offset 체크포인트
        if file_counts[file_path] % PROGRESS_EVERY == 0:
            result_queue.put(("FILE_PROGRESS", file_path, file_counts[file_path]))

    for h in handles.values():
        try:
            h.flush()
            h.close()
        except Exception:
            pass


# ── Phase1Worker ───────────────────────────────────────────────────────────────
def _phase1_worker(file_list, result_queue, dataset_name, domain,
                   num_buckets, num_perm, text_field, done_files, file_offsets):
    """
    file_list 내 파일들을 순서대로 처리.
    done_files에 있는 파일은 스킵.
    file_offsets에 offset이 있는 파일은 해당 doc부터 재처리.
    """
    for file_path in file_list:
        if file_path in done_files:
            continue

        start_offset = file_offsets.get(file_path, 0)

        try:
            for i, (raw_doc, _) in enumerate(iter_raw_files(file_path)):
                if i < start_offset:
                    continue
                result = normalize_and_bucket(
                    raw_doc, dataset_name, domain,
                    num_buckets, num_perm, text_field,
                )
                if result is None:
                    continue
                normalized_doc, bucket_id = result
                result_queue.put((normalized_doc, bucket_id, file_path))
        except Exception as e:
            print(f"[WARN] Phase1 worker skip file {file_path}: {e}", flush=True)
            continue

        # 파일 완료 신호
        result_queue.put((None, None, file_path))


# ── Phase 1 오케스트레이터 ─────────────────────────────────────────────────────
def run_phase1(dataset_name, domain, raw_dir, cfg):
    """
    Phase 1 실행. 완료 시 버킷 파일이 BUCKET_DIR/{dataset_name}/bucket_N.jsonl 에 생성됨.
    """
    num_workers = cfg["phase1"]["num_workers"]
    num_buckets = cfg["num_buckets"]
    num_perm    = cfg["minhash_num_perm"]
    text_field  = cfg.get("text_field")  # datasets.yaml에서 주입 

    print(f"\n[Phase1] {dataset_name} — raw_dir={raw_dir}", flush=True)

    ckpt = Phase1Checkpoint(dataset_name) 

    if ckpt.is_phase_done():
        print(f"[Phase1] {dataset_name} — already done, skip", flush=True)
        return

    all_files    = list_raw_files(raw_dir)
    done_files   = ckpt.done_files
    file_offsets = ckpt.file_offsets
    pending      = [f for f in all_files if f not in done_files]

    if not pending:
        print(f"[Phase1] {dataset_name} — all files already processed", flush=True)
        ckpt.mark_phase_done()
        return

    print(f"[Phase1] {dataset_name} — {len(pending)} files to process "
          f"({len(done_files)} already done)", flush=True)

    # result_queue: worker → writer
    result_queue = mp.Queue(maxsize=5000)

    # BucketWriter 시작
    writer_proc = mp.Process(
        target=_bucket_writer,
        args=(result_queue, dataset_name, num_buckets),
        daemon=False,
    )
    writer_proc.start()

    # 파일을 num_workers 개로 균등 분배
    chunks = [[] for _ in range(num_workers)]
    for i, f in enumerate(pending):
        chunks[i % num_workers].append(f)

    workers = []
    for chunk in chunks:
        if not chunk:
            continue
        p = mp.Process(
            target=_phase1_worker,
            args=(chunk, result_queue, dataset_name, domain,
                  num_buckets, num_perm, text_field, done_files, file_offsets),
            daemon=False,
        )
        p.start()
        workers.append(p)

    # 체크포인트 수신 루프 (writer가 FILE_DONE 신호를 result_queue에 반환)
    active_workers = len(workers)
    pending_set = set(pending)

    # 워커 완료 대기를 별도 스레드로 처리
    import threading

    def _wait_workers():
        for w in workers:
            w.join()
        result_queue.put("STOP")

    threading.Thread(target=_wait_workers, daemon=True).start()

    # writer로부터 FILE_DONE 수신
    while True:
        item = result_queue.get()

        if item == "STOP":
            break

        if isinstance(item, tuple) and item[0] == "FILE_PROGRESS":
            _, file_path, count = item
            ckpt.update_file_offset(file_path, count)

        elif isinstance(item, tuple) and len(item) == 3 and item[0] == "FILE_DONE":
            _, file_path, count = item
            ckpt.mark_file_done(file_path, count)
            pending_set.discard(file_path)
            ts = datetime.now(KST).strftime("%H:%M:%S")
            print(f"[{ts}][Phase1] {dataset_name} — file done: "
                  f"{os.path.basename(file_path)} ({count:,} docs written) "
                  f"[{len(all_files)-len(pending_set)}/{len(all_files)}]", flush=True)

    writer_proc.join()

    ckpt.mark_phase_done()
    print(f"[Phase1] {dataset_name} — complete. total_written={ckpt.total_written:,}", flush=True)
