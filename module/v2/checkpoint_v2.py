"""
v2 체크포인트 관리

Phase 1: 데이터셋별 파일 단위 진행 추적
  - checkpoint/v2/phase1/{dataset}.json
  - {"done_files": [...], "total_written": N, "file_offsets": {path: N}}

Phase 2: 버킷별 진행 추적
  - checkpoint/v2/phase2/{dataset}_bucket_{N}.ckpt
  - {"offset": N, "stats": {...}, "domain_tokens": {...}, "dataset_tokens": {...}, "done": bool}
"""

import json
import os


CKPT_BASE = "checkpoint/v2"
PHASE1_DIR = os.path.join(CKPT_BASE, "phase1")
PHASE2_DIR = os.path.join(CKPT_BASE, "phase2")
RESULT_DIR = os.path.join(CKPT_BASE, "results")


def _atomic_write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def _load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return None


# ── Phase 1 ───────────────────────────────────────────────────────────────────
class Phase1Checkpoint:
    def __init__(self, dataset_name):
        os.makedirs(PHASE1_DIR, exist_ok=True)
        self.path = os.path.join(PHASE1_DIR, f"{dataset_name}.json")
        data = _load_json(self.path) or {}
        self.done_files = set(data.get("done_files", []))
        self.total_written = data.get("total_written", 0)
        self.file_offsets = data.get("file_offsets", {})  # {file_path: written_count}

    def is_done(self, file_path):
        return file_path in self.done_files

    def update_file_offset(self, file_path, count):
        self.file_offsets[file_path] = count
        _atomic_write(self.path, {
            "done_files":   list(self.done_files),
            "total_written": self.total_written,
            "file_offsets": self.file_offsets,
        })

    def get_file_offset(self, file_path) -> int:
        return self.file_offsets.get(file_path, 0)

    def mark_file_done(self, file_path, written_count):
        self.done_files.add(file_path)
        self.total_written += written_count
        self.file_offsets.pop(file_path, None)  # 완료된 파일은 offset 제거
        _atomic_write(self.path, {
            "done_files":    list(self.done_files),
            "total_written": self.total_written,
            "file_offsets":  self.file_offsets,
        })

    def is_phase_done(self):
        data = _load_json(self.path) or {}
        return data.get("phase_done", False)

    def mark_phase_done(self):
        data = _load_json(self.path) or {}
        data["phase_done"] = True
        _atomic_write(self.path, data)


# ── Phase 2 ───────────────────────────────────────────────────────────────────
EMPTY_STATS = lambda: {
    "input": 0, "quality_fail": 0, "lang_fail": 0,
    "toxic_fail": 0, "exact_dup": 0, "near_dup": 0,
    "audit_fail": 0, "final": 0,
}


class Phase2Checkpoint:
    def __init__(self, dataset_name, bucket_idx):
        os.makedirs(PHASE2_DIR, exist_ok=True)
        os.makedirs(RESULT_DIR, exist_ok=True)
        self.path = os.path.join(PHASE2_DIR, f"{dataset_name}_bucket_{bucket_idx}.ckpt")
        self.result_path = os.path.join(RESULT_DIR, f"{dataset_name}_bucket_{bucket_idx}.result.json")

    def load(self):
        data = _load_json(self.path) or {}
        return {
            "offset":         data.get("offset", 0),
            "stats":          data.get("stats", EMPTY_STATS()),
            "domain_tokens":  data.get("domain_tokens", {}),
            "dataset_tokens": data.get("dataset_tokens", {}),
            "done":           data.get("done", False),
        }

    def save(self, offset, stats, domain_tokens, dataset_tokens):
        _atomic_write(self.path, {
            "offset":         offset,
            "stats":          stats,
            "domain_tokens":  domain_tokens,
            "dataset_tokens": dataset_tokens,
        })

    def mark_done(self, stats, domain_tokens, dataset_tokens):
        result = {
            "done":           True,
            "stats":          stats,
            "domain_tokens":  domain_tokens,
            "dataset_tokens": dataset_tokens,
        }
        _atomic_write(self.path, result)
        _atomic_write(self.result_path, result)

    def is_done(self):
        return (self.load()).get("done", False)

    def load_result(self):
        return _load_json(self.result_path)
