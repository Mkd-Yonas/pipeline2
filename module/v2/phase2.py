"""
Phase 2: Bucket → Filter → Dedup → Token → Shard

각 버킷 파일에 대해:
  Quality Filter → Language Filter → Toxicity Filter →
  Exact Dedup → Near Dedup → Token Count → domain별 shard 출력

Supervisor가 mp.Process 워커를 관리.
워커 사망 시 Phase2Checkpoint offset에서 자동 재시작.
max_restarts 초과 시 failed 목록에 기록하고 계속 진행.
"""

import json
import multiprocessing as mp
import os
from collections import deque
from datetime import datetime, timezone, timedelta

from module.core.quality_filter import QualityFilter
from module.core.language_filter import LanguageFilter
from module.core.toxicity_filter import ToxicFilter
from module.stage2.deduplicator import Deduplicator
from module.stage2.auditor import Auditor
from module.stage2.tokenizer_counter import TokenCounter
from module.v2.checkpoint_v2 import Phase2Checkpoint, RESULT_DIR

KST = timezone(timedelta(hours=9))
BUCKET_DIR = "data/v2/buckets"
SHARD_DIR  = "data/v2/shards"
MAX_DOCS_PER_SHARD = 5_000_000


def _ts():
    return datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")


# ── Shard Writer 헬퍼 ─────────────────────────────────────────────────────────
class ShardWriter:
    def __init__(self, dataset_name, bucket_idx, shard_base):
        self.dataset_name = dataset_name
        self.bucket_idx   = bucket_idx
        self.shard_base   = shard_base
        self.handles      = {}   # domain → file handle
        self.counts       = {}   # domain → count in current shard
        self.shard_idx    = {}   # domain → shard index

    def write(self, domain, doc):
        if domain not in self.handles or self.counts.get(domain, 0) >= MAX_DOCS_PER_SHARD:
            # 새 shard 열기
            self.shard_idx[domain] = self.shard_idx.get(domain, -1) + 1
            shard_dir = os.path.join(self.shard_base, domain)
            os.makedirs(shard_dir, exist_ok=True)
            path = os.path.join(
                shard_dir,
                f"{self.dataset_name}_bucket{self.bucket_idx}_shard{self.shard_idx[domain]}.jsonl"
            )
            if domain in self.handles:
                try: self.handles[domain].close()
                except: pass
            self.handles[domain] = open(path, "a", encoding="utf-8")
            self.counts[domain]  = 0

        self.handles[domain].write(json.dumps(doc, ensure_ascii=False) + "\n")
        self.counts[domain] = self.counts.get(domain, 0) + 1

    def close(self):
        for h in self.handles.values():
            try: h.close()
            except: pass


# ── Phase2 Worker ─────────────────────────────────────────────────────────────
def _phase2_worker(args):
    dataset_name, bucket_idx, bucket_path, start_line, total_lines, cfg = args

    ckpt = Phase2Checkpoint(dataset_name, bucket_idx)
    state = ckpt.load()
    stats          = state["stats"]
    domain_tokens  = state["domain_tokens"]
    dataset_tokens = state["dataset_tokens"]

    # ── 필터 초기화 ────────────────────────────────────────────────────────────
    try:
        quality_cfg  = cfg.get("filters", {}).get("quality", {})
        lang_cfg     = cfg.get("filters", {}).get("language", {})
        toxic_cfg    = cfg.get("filters", {}).get("toxicity", {})

        quality_filter  = QualityFilter(
            min_chars=quality_cfg.get("min_chars", 200),
            max_chars=quality_cfg.get("max_chars", 1_000_000),
        )
        language_filter = LanguageFilter(
            model_path=cfg.get("fasttext_model", "lid.176.bin"),
            confidence_threshold=lang_cfg.get("confidence_threshold", 0.75),
        )
        toxic_filter    = ToxicFilter()
        dedup           = Deduplicator()
        auditor         = Auditor()
        token_counter   = TokenCounter(cfg.get("tokenizer_path", "tokenizer/keural_tokenizer.model"))
    except Exception as e:
        print(f"[ERROR] Phase2 bucket {bucket_idx} init failed: {e}", flush=True)
        return

    exempt_domains = set(cfg.get("filters", {}).get("toxicity", {}).get("exempt_domains", ["code"]))
    shard_writer   = ShardWriter(dataset_name, bucket_idx, SHARD_DIR)

    print(f"[Phase2] {dataset_name} bucket {bucket_idx} — start (PID={os.getpid()})", flush=True)

    with open(bucket_path, "r", encoding="utf-8") as f:
        if start_line > 0:
            print(f"[Phase2] {dataset_name} bucket {bucket_idx} — resume from line {start_line}", flush=True)

        for line_idx, line in enumerate(f):
            if line_idx < start_line:
                continue

            # 체크포인트 1000줄마다
            if line_idx % 1000 == 0 and line_idx > 0:
                ckpt.save(line_idx, stats, domain_tokens, dataset_tokens)

            try:
                doc = json.loads(line)
            except Exception:
                continue

            doc_id  = doc.get("id")
            text    = doc.get("text")
            domain  = doc.get("domain", "unknown")
            dataset = doc.get("dataset", dataset_name)

            if not doc_id or not text:
                continue

            stats["input"] += 1

            # 1. Quality Filter
            if not quality_filter.keep(text, domain=domain):
                stats["quality_fail"] += 1
                continue

            # 2. Language Filter (code 도메인 면제)
            if domain not in exempt_domains:
                passed, lang, conf = language_filter.check(text)
                if not passed:
                    stats["lang_fail"] += 1
                    continue

            # 3. Toxicity Filter (code 도메인 면제)
            if domain not in exempt_domains:
                text, removed = toxic_filter.process(text)
                if removed:
                    stats["toxic_fail"] += 1
                    continue
                doc["text"] = text

            # 4. Exact Dedup
            if dedup.is_exact_duplicate(text):
                stats["exact_dup"] += 1
                continue

            # 5. Near Dedup
            if dedup.is_near_duplicate(text, doc_id):
                stats["near_dup"] += 1
                continue

            # 6. Token Count + Audit
            tokens = token_counter.count(text)
            doc["tokens_count"] = tokens
            doc["char_count"]   = len(text)

            if not auditor.validate_document(doc):
                stats["audit_fail"] += 1
                continue

            stats["final"] += 1
            domain_tokens[domain]   = domain_tokens.get(domain, 0) + tokens
            dataset_tokens[dataset] = dataset_tokens.get(dataset, 0) + tokens

            shard_writer.write(domain, doc)

    shard_writer.close()

    ckpt.mark_done(stats, domain_tokens, dataset_tokens)
    print(f"[Phase2] {dataset_name} bucket {bucket_idx} — done. "
          f"final={stats['final']:,} / input={stats['input']:,}", flush=True)


# ── Supervisor ────────────────────────────────────────────────────────────────
class Phase2Supervisor:
    def __init__(self, dataset_name, bucket_tasks, cfg):
        self.dataset_name = dataset_name
        self.pending      = deque(bucket_tasks)
        self.cfg          = cfg
        self.num_workers  = cfg["phase2"]["num_workers"]
        self.max_restarts = cfg["phase2"]["max_restarts"]
        self.check_interval = cfg["phase2"].get("check_interval", 10)

        # slot: bucket_idx → {process, args, restarts}
        self.active   = {}
        self.results  = []
        self.failed   = []
        self.total    = len(bucket_tasks)
        self.completed = 0 

    def _launch(self, args, restarts=0):
        dataset_name, bucket_idx, bucket_path, start_line, total_lines, cfg = args
        # 재시작 시 체크포인트에서 offset 갱신
        if restarts > 0:
            ckpt = Phase2Checkpoint(dataset_name, bucket_idx)
            offset = ckpt.load().get("offset", 0)
            args = (dataset_name, bucket_idx, bucket_path, offset, total_lines, cfg)

        p = mp.Process(target=_phase2_worker, args=(args,), daemon=False)
        p.start()
        self.active[bucket_idx] = {"process": p, "args": args, "restarts": restarts}
        status = "RESTART" if restarts else "LAUNCH"
        print(f"[{_ts()}][Supervisor] {status} bucket {bucket_idx} "
              f"(PID={p.pid}, attempt={restarts+1})", flush=True)

    def _collect(self, bucket_idx, slot):
        slot["process"].join()
        ckpt = Phase2Checkpoint(self.dataset_name, bucket_idx)
        result = ckpt.load_result()
        if result and result.get("done"):
            self.results.append(result)
            self.completed += 1
            print(f"[{_ts()}][Supervisor] bucket {bucket_idx} collected "
                  f"({self.completed}/{self.total})", flush=True)
        elif slot["restarts"] < self.max_restarts:
            print(f"[{_ts()}][Supervisor] bucket {bucket_idx} failed, restarting "
                  f"(attempt {slot['restarts']+1}/{self.max_restarts})", flush=True)
            self._launch(slot["args"], restarts=slot["restarts"] + 1)
        else:
            print(f"[{_ts()}][Supervisor] bucket {bucket_idx} FAILED after "
                  f"{self.max_restarts} restarts", flush=True)
            self.failed.append(bucket_idx)

    def _fill(self):
        while len(self.active) < self.num_workers and self.pending:
            args = self.pending.popleft()
            self._launch(args)

    def run(self):
        import time
        self._fill()

        while self.active or self.pending:
            time.sleep(self.check_interval)

            for bucket_idx, slot in list(self.active.items()):
                if not slot["process"].is_alive():
                    del self.active[bucket_idx]
                    self._collect(bucket_idx, slot)

            self._fill()

            print(
                f"[{_ts()}][Supervisor] {self.dataset_name} — "
                f"active={len(self.active)} pending={len(self.pending)} "
                f"done={self.completed}/{self.total} failed={len(self.failed)}",
                flush=True,
            )

        if self.failed:
            print(f"[Supervisor] WARNING — failed buckets: {self.failed}", flush=True)

        return self.results


# ── Phase 2 오케스트레이터 ─────────────────────────────────────────────────────
def run_phase2(dataset_name, cfg):
    bucket_dir = os.path.join(BUCKET_DIR, dataset_name)
    if not os.path.exists(bucket_dir):
        print(f"[Phase2] {dataset_name} — no bucket dir, skip", flush=True)
        return {}

    bucket_files = sorted([
        os.path.join(bucket_dir, f)
        for f in os.listdir(bucket_dir)
        if f.startswith("bucket_") and f.endswith(".jsonl")
    ])
    if not bucket_files:
        print(f"[Phase2] {dataset_name} — no bucket files, skip", flush=True)
        return {}

    print(f"\n[Phase2] {dataset_name} — {len(bucket_files)} buckets", flush=True)

    tasks    = []
    skipped  = []

    for bucket_path in bucket_files:
        # bucket_idx 파싱: bucket_N.jsonl
        bname      = os.path.basename(bucket_path)
        bucket_idx = int(bname.replace("bucket_", "").replace(".jsonl", ""))

        ckpt = Phase2Checkpoint(dataset_name, bucket_idx)
        state = ckpt.load()

        if state["done"]:
            skipped.append(state)
            continue

        total_lines = sum(1 for _ in open(bucket_path, "r", encoding="utf-8"))
        tasks.append((dataset_name, bucket_idx, bucket_path,
                      state["offset"], total_lines, cfg))

    if skipped:
        print(f"[Phase2] {dataset_name} — {len(skipped)} buckets already done (skip)", flush=True)

    results = list(skipped)

    if tasks:
        supervisor = Phase2Supervisor(dataset_name, tasks, cfg)
        results   += supervisor.run()

    # aggregate
    total_stats    = {
        "input": 0, "quality_fail": 0, "lang_fail": 0,
        "toxic_fail": 0, "exact_dup": 0, "near_dup": 0,
        "audit_fail": 0, "final": 0,
    }
    domain_tokens  = {}
    dataset_tokens = {}

    for res in results:
        if not res:
            continue
        for k, v in res.get("stats", {}).items():
            total_stats[k] = total_stats.get(k, 0) + v
        for d, t in res.get("domain_tokens", {}).items():
            domain_tokens[d] = domain_tokens.get(d, 0) + t
        for ds, t in res.get("dataset_tokens", {}).items():
            dataset_tokens[ds] = dataset_tokens.get(ds, 0) + t

    return {
        "stats":          total_stats,
        "domain_tokens":  domain_tokens,
        "dataset_tokens": dataset_tokens,
    }
