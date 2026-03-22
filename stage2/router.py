import os
import hashlib


class Router:
    """
    문서를 bucket으로 분배하는 모듈

    - doc 단위 routing
    - deterministic partition
    - bucket 기반 병렬 처리 지원
    """

    def __init__(self, bucket_dir, num_buckets=256, mode="id"):
        """
        mode:
            - "id": doc_id 기반
            - "content": text 기반 (더 안전)
        """
        self.bucket_dir = bucket_dir
        self.num_buckets = num_buckets
        self.mode = mode

        os.makedirs(self.bucket_dir, exist_ok=True)

    # =========================
    # hash function
    # =========================
    def _hash(self, value: str) -> int:
        h = hashlib.md5(value.encode("utf-8")).hexdigest()
        return int(h, 16)

    # =========================
    # bucket id 계산
    # =========================
    def _get_bucket_id(self, doc):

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