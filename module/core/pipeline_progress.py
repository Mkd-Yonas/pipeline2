import os
import json
from datetime import datetime, timezone, timedelta

STAGES = ["stage0", "stage05", "stage1", "stage2"]

class PipelineProgress:
    """
    데이터셋별 스테이지 완료 상태를 추적.
    checkpoint/pipeline_progress.json 에 저장.
    """

    def __init__(self, path="checkpoint/pipeline_progress.json"):
        self.path = path
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._data = self._load()

    def _load(self):
        if not os.path.exists(self.path):
            return {}
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2, ensure_ascii=False)

    def _kst(self):
        return datetime.now(timezone(timedelta(hours=9))).isoformat()

    def is_done(self, dataset, stage):
        return self._data.get(dataset, {}).get(stage) == "done"

    def mark_done(self, dataset, stage):
        if dataset not in self._data:
            self._data[dataset] = {}
        self._data[dataset][stage] = "done"
        self._data[dataset][f"{stage}_at"] = self._kst()
        self._save()

    def mark_running(self, dataset, stage):
        if dataset not in self._data:
            self._data[dataset] = {}
        self._data[dataset][stage] = "running"
        self._data[dataset][f"{stage}_at"] = self._kst()
        self._save()

    def get_status(self, dataset, stage):
        return self._data.get(dataset, {}).get(stage)

    def summary(self):
        return self._data
