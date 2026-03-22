import os
import json
from datetime import datetime, UTC


class NormalizeCheckpoint:

    def __init__(self, path="normalize_checkpoint/normalize_checkpoint.json"):
        self.path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)

    def load(self):
        if not os.path.exists(self.path):
            return None
        with open(self.path) as f:
            return json.load(f)

    def save(self, dataset, line_idx, doc_id):
        state = self.load()

        state[dataset] = {
            "line_index": line_idx,
            "doc_id": doc_id,
            "updated_at": datetime.now(UTC).isoformat()
        }

        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(state, f, indent=2)

        os.replace(tmp, self.path)

    def get(self, dataset):
        state = self.load()
        if dataset not in state:
            return 0, 0
        return state[dataset]["line_index"], state[dataset]["doc_id"]

    def is_done(self, dataset):
        # optional (지금은 안 써도 됨)
        return False