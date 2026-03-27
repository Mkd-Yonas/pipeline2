import json
import os
import threading


class Stage2Checkpoint:
    """
    Stage2 전용 체크포인트

    특징:
    - file_path → line_idx 저장
    - atomic save (파일 깨짐 방지)
    - thread-safe (향후 확장 대비)
    - 확장 가능 (quota, metadata 등)
    """

    def __init__(self, path="checkpoint/stage2_checkpoint/stage2_checkpoint.json"):
        self.path = path
        self.lock = threading.Lock()
        os.makedirs(os.path.dirname(self.path), exist_ok=True)

        if os.path.exists(self.path):
            try:
                with open(self.path, "r") as f:
                    self.state = json.load(f)
            except:
                # 파일 깨졌을 경우 복구
                self.state = {}
        else:
            self.state = {}

    # =========================
    # get
    # =========================
    def get(self, key):
        """
        key: file_path
        return: 마지막 처리 line index
        """
        return self.state.get(key, 0)

    # =========================
    # save
    # =========================
    def save(self, key, value):
        """
        key: file_path
        value: line index
        """
        with self.lock:
            self.state[key] = value
            self._atomic_write()

    # =========================
    # atomic write
    # =========================
    def _atomic_write(self):
        """
        안전한 파일 저장 (중간 깨짐 방지)
        """
        tmp_path = self.path + ".tmp"

        with open(tmp_path, "w") as f:
            json.dump(self.state, f, indent=2)

        os.replace(tmp_path, self.path)

    # =========================
    # reset (옵션)
    # =========================
    def reset(self):
        """
        checkpoint 초기화
        """
        with self.lock:
            self.state = {}
            self._atomic_write()

    # =========================
    # delete key (옵션)
    # =========================
    def delete(self, key):
        with self.lock:
            if key in self.state:
                del self.state[key]
                self._atomic_write()

    # =========================
    # 전체 상태 반환 (디버깅용)
    # =========================
    def get_all(self):
        return self.state