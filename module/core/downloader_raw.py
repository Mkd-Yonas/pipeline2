import os
import json
from datetime import datetime, timezone, timedelta


class DownloadCheckpoint:
    """
    Download checkpoint manager
    - dataset별 다운로드 진행 상태 관리
    """

    def __init__(self, path="checkpoint/download_checkpoint/download_checkpoint.json"):
        self.path = path
        os.makedirs(os.path.dirname(self.path), exist_ok=True)

    def load(self):
        if not os.path.exists(self.path):
            return None

        with open(self.path, "r", encoding="utf-8") as f:
            return json.load(f)

    def save(self, dataset_name, index, status="running"):
        state = self.load() or {}

        KST = timezone(timedelta(hours=9))
        updated_at = datetime.now(KST).isoformat()

        state[dataset_name] = {
            "last_index": index,
            "status": status,
            "updated_at": updated_at
        }

        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)

        os.replace(tmp, self.path)

    def get_index(self, dataset_name):

        state = self.load() or {}

        return state.get(dataset_name, {}).get("last_index", 0)

    def is_done(self, dataset_name):

        state = self.load() or {}

        return state.get(dataset_name, {}).get("status") == "done"

    def exists(self, dataset_name):
        state = self.load()
        if state is None:
            return False

        return dataset_name in state

    def clear(self, dataset_name=None):
        if not os.path.exists(self.path):
            return

        if dataset_name is None:
            os.remove(self.path)
            return

        state = self.load()
        if dataset_name in state:
            del state[dataset_name]

        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)



class IntegrityValidator:
    """
    Raw data integrity validator
    """

    def __init__(self, log_dir="logs/downloader_log"):
        self.log_dir = log_dir
        os.makedirs(self.log_dir, exist_ok=True)

    def validate(self, file_path, dataset_name):

        total_lines = 0
        corrupted_lines = 0
        encoding_errors = 0

        if not os.path.exists(file_path):
            print(f"[ERROR] File not found: {file_path}")
            return False

        with open(file_path, "rb") as f:
            for i, raw_line in enumerate(f):

                try:
                    line = raw_line.decode("utf-8")
                except UnicodeDecodeError:
                    encoding_errors += 1
                    continue

                if "�" in line:
                    encoding_errors += 1

                try:
                    json.loads(line)
                    total_lines += 1
                except Exception:
                    corrupted_lines += 1

        valid = (corrupted_lines == 0) and (encoding_errors == 0)

        result = {
            "dataset": dataset_name,
            "file_path": file_path,
            "total_lines": total_lines,
            "corrupted_lines": corrupted_lines,
            "encoding_errors": encoding_errors,
            "valid": valid,
            "timestamp": datetime.now().isoformat()
        }

        self._save_log(dataset_name, result)

        print(
            f"[VALIDATION] {dataset_name} | "
            f"lines={total_lines} corrupted={corrupted_lines} encoding_errors={encoding_errors}"
        )

        if total_lines > 0 and encoding_errors / total_lines > 0.05:
            valid = False

        return valid

    def _save_log(self, dataset_name, result):
        safe_name = dataset_name.replace("/", "_")
        log_path = os.path.join(self.log_dir, f"{safe_name}.json")

        with open(log_path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)