import os
import hashlib
from datasketch import MinHash


class Router:
    """
    문서를 bucket으로 분배하는 모듈

    - doc 단위 routing
    - deterministic partition
    - bucket 기반 병렬 처리 지원
    """

    def __init__(self, bucket_dir, num_buckets=64, mode="id", num_perm=128):
        """
        mode:
            - "id": doc_id 기반
            - "content": text 기반 (MD5)
            - "minhash": MinHash 첫 번째 hashvalue 기반 (near-dup 친화적)
        """
        self.bucket_dir = bucket_dir
        self.num_buckets = num_buckets
        self.mode = mode
        self.num_perm = num_perm

        os.makedirs(self.bucket_dir, exist_ok=True)

    # =========================
    # hash function
    # =========================
    def _hash(self, value: str) -> int:
        h = hashlib.md5(value.encode("utf-8")).hexdigest()
        return int(h, 16)

    # =========================
    # minhash bucket id
    # near-dup일수록 같은 버킷에 떨어질 확률 ≈ Jaccard similarity
    # =========================
    def _minhash_bucket_id(self, text):
        words = text.split()
        if len(words) < 5:
            return None
        m = MinHash(num_perm=self.num_perm)
        for i in range(len(words) - 2):
            shingle = " ".join(words[i:i+3])
            m.update(shingle.encode("utf-8"))
        return int(m.hashvalues[0]) % self.num_buckets

    # =========================
    # bucket id 계산
    # =========================
    def _get_bucket_id(self, doc):

        if self.mode == "minhash":
            text = doc.get("text", "")
            bucket_id = self._minhash_bucket_id(text)
            if bucket_id is not None:
                return bucket_id
            # 텍스트 너무 짧으면 doc_id 기반 폴백
            key = doc.get("id") or doc.get("doc_id")
            return self._hash(str(key)) % self.num_buckets if key else None

        if self.mode == "content":
            key = doc.get("text", "")
        else:
            key = doc.get("id") or doc.get("doc_id")

        if key is None:
            return None

        return self._hash(key) % self.num_buckets

    # =========================
    # routing (doc 단위)
    # =========================
    def route_doc(self, doc, writer):

        bucket_id = self._get_bucket_id(doc)

        if bucket_id is None:
            return

        writer.write(self.bucket_dir, bucket_id, doc)