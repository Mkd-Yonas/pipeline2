# core/Savepoint1.py

import os
import json
from datetime import datetime, timezone, timedelta


class Savepoint:
    """
    Stage1 진행상황 저장
    """

    def __init__(self, path="checkpoint/savepoint/stage1_savepoint.json"):
        self.path = path
        os.makedirs(os.path.dirname(self.path), exist_ok=True)

    def load(self, dataset):

        if not os.path.exists(self.path):
            return None

        with open(self.path, "r", encoding="utf-8") as f:
            data = json.load(f)

        return data.get(dataset)

    def save(self, dataset, state):

        KST = timezone(timedelta(hours=9))

        if os.path.exists(self.path):
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = {}

        data[dataset] = {
            "index": state["index"],
            "stats": state["stats"],
            "status": state.get("status", "in_progress"),
            "updated_at": datetime.now(KST).isoformat()
        }

        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)