import os
import glob


class BucketWorker:
    """
    bucket 파일 관리 모듈

    역할:
    - bucket 파일 목록 조회
    - 정렬 및 필터링
    - (확장) shard 완료 후 cleanup 가능

    실제 "worker" 아님
    """

    def __init__(self, bucket_dir):
        self.bucket_dir = bucket_dir

    # =========================
    # bucket 파일 리스트
    # =========================
    def list_buckets(self):

        pattern = os.path.join(self.bucket_dir, "bucket_*.jsonl")
        files = glob.glob(pattern)

        # deterministic ordering (중요)
        files = sorted(files)

        return files

    # =========================
    # bucket 개수
    # =========================
    def count(self):
        return len(self.list_buckets())

    # =========================
    # 특정 bucket 가져오기
    # =========================
    def get_bucket(self, idx):
        files = self.list_buckets()

        if idx < 0 or idx >= len(files):
            return None

        return files[idx]

    # =========================
    # (옵션) bucket 삭제
    # =========================
    def cleanup(self):
        """
        bucket 파일 삭제 (선택적)
        """
        files = self.list_buckets()

        for path in files:
            try:
                os.remove(path)
            except:
                pass