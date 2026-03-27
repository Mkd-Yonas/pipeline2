import json
import os


class GlobalCheckpoint:
    """
    중앙 파이프라인 체크포인트

    저장:
    - round
    - stage (마지막 완료 단계)
    - quota 상태
    """

    def __init__(self, path="checkpoint/globalcheckpoint/global_checkpoint.json"):
        self.path = path

        if os.path.exists(self.path):
            try:
                with open(self.path, "r") as f:
                    self.state = json.load(f)
            except:
                self.state = self._init_state()
        else:
            self.state = self._init_state()

    def _init_state(self):
        return {
            "round": 0,  
            "stage": None,
            "quota": None
        }

    # =========================
    # load
    # =========================
    def get_round(self):
        return self.state.get("round", 0)

    def get_stage(self):
        return self.state.get("stage", None)

    def get_quota_state(self):
        return self.state.get("quota", None)

    # =========================
    # save
    # =========================
    def save(self, round_i, stage, quota=None):
        self.state["round"] = round_i
        self.state["stage"] = stage

        if quota:
            self.state["quota"] = quota.to_dict()

        self._write()

    def _write(self):
        tmp = self.path + ".tmp"

        with open(tmp, "w") as f:
            json.dump(self.state, f, indent=2)

        os.replace(tmp, self.path)

    # =========================
    # reset
    # =========================
    def reset(self):
        self.state = self._init_state()
        self._write()