import hashlib
import pickle
import os
from datasketch import MinHash, MinHashLSH


class Deduplicator:
    """
    Deduplication module

    - exact duplicate (hash 기반)
    - near duplicate (MinHash + LSH)
    """

    def __init__(self, threshold=0.85, num_perm=128):

        self.threshold = threshold
        self.num_perm = num_perm

        # exact duplicate
        self.seen_hashes = set()

        # near duplicate
        self.lsh = MinHashLSH(
            threshold=self.threshold,
            num_perm=self.num_perm
        )

        self.total = 0
        self.exact_removed = 0
        self.near_removed = 0

    # =========================
    # hash
    # =========================
    def _hash_text(self, text):
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    # =========================
    # exact duplicate
    # =========================
    def is_exact_duplicate(self, text):

        h = self._hash_text(text)

        if h in self.seen_hashes:
            self.exact_removed += 1
            return True

        self.seen_hashes.add(h)
        return False

    # =========================
    # MinHash 생성
    # =========================
    def _create_minhash(self, text):

        words = text.split()

        # 너무 짧으면 skip
        if len(words) < 5:
            return None

        m = MinHash(num_perm=self.num_perm)

        # 3-gram shingle (최대 10000개 cap — 긴 문서에서 hang 방지)
        MAX_SHINGLES = 10000
        for i in range(min(len(words) - 2, MAX_SHINGLES)):
            shingle = " ".join(words[i:i+3])
            m.update(shingle.encode("utf-8"))

        return m

    # =========================
    # near duplicate
    # =========================
    def is_near_duplicate(self, text, doc_id):

        m = self._create_minhash(text)

        if m is None:
            return False

        result = self.lsh.query(m)

        if result:
            self.near_removed += 1
            return True

        self.lsh.insert(str(doc_id), m)
        return False

    # =========================
    # 상태 저장/로드 (cross-dataset dedup용)
    # =========================
    def save_state(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        state = {
            "seen_hashes": self.seen_hashes,
            "lsh": self.lsh,
        }
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            pickle.dump(state, f)
        os.replace(tmp, path)

    def load_state(self, path):
        if not os.path.exists(path):
            return
        try:
            with open(path, "rb") as f:
                state = pickle.load(f)
            self.seen_hashes = state["seen_hashes"]
            self.lsh = state["lsh"]
        except Exception as e:
            print(f"[WARN] dedup state load failed ({path}): {e} — starting fresh")

    # =========================
    # summary
    # =========================
    def summary(self):
        return {
            "total_seen": len(self.seen_hashes),
            "exact_removed": self.exact_removed,
            "near_removed": self.near_removed
        }