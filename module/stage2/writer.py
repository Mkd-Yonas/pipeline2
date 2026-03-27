import os
import json


class Writer:
    """
    bucket 파일에 write 담당

    특징:
    - 파일 핸들 캐싱 (성능)
    - lazy open
    - 안전한 flush/close
    """

    def __init__(self, max_open_files=128):
        self.handles = {}   # path → file handle
        self.max_open_files = max_open_files

    # =========================
    # 경로 생성
    # =========================
    def _get_path(self, bucket_dir, bucket_id):
        return os.path.join(bucket_dir, f"bucket_{bucket_id}.jsonl")

    # =========================
    # 파일 핸들 관리
    # =========================
    def _get_handle(self, path):

        # 이미 열려있으면 재사용
        if path in self.handles:
            return self.handles[path]

        # 핸들 수 제한 (중요)
        if len(self.handles) >= self.max_open_files:
            self._evict_one()

        os.makedirs(os.path.dirname(path), exist_ok=True)

        f = open(path, "a", encoding="utf-8")
        self.handles[path] = f

        return f

    def _evict_one(self):
        """
        핸들 하나 닫기 (LRU 간단 버전)
        """
        path, f = self.handles.popitem()
        try:
            f.close()
        except:
            pass

    # =========================
    # write
    # =========================
    def write(self, bucket_dir, bucket_id, doc):

        path = self._get_path(bucket_dir, bucket_id)
        f = self._get_handle(path)

        try:
            f.write(json.dumps(doc, ensure_ascii=False) + "\n")
        except Exception as e:
            # 깨진 doc 방어
            return

    # =========================
    # flush (옵션)
    # =========================
    def flush_all(self):
        for f in self.handles.values():
            try:
                f.flush()
            except:
                pass

    # =========================
    # close
    # =========================
    def close_all(self):
        for f in self.handles.values():
            try:
                f.close()
            except:
                pass
        self.handles.clear()