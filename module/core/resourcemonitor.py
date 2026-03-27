# core/resourcemonitor.py

import psutil
import time
import os
import json
from datetime import datetime, timezone, timedelta


class ResourceMonitor:
    """
    CPU / Memory 사용량 모니터링
    """

    def __init__(self, log_dir="logs/resource"):
        self.log_dir = log_dir
        os.makedirs(self.log_dir, exist_ok=True)

    def collect(self):

        cpu = psutil.cpu_percent(interval=None)
        memory = psutil.virtual_memory().percent

        return {
            "cpu": cpu,
            "memory": memory
        }

    def log(self, prefix="STAGE1"):

        stats = self.collect()

        KST = timezone(timedelta(hours=9))

        record = {
            "timestamp": datetime.now(KST).isoformat(),
            "cpu": stats["cpu"],
            "memory": stats["memory"]
        }

        path = os.path.join(self.log_dir, f"{prefix}.json")

        with open(path, "w") as f:
            json.dump(record, f, indent=2)

        print(
            f"[RESOURCE] {prefix} | CPU={stats['cpu']}% MEM={stats['memory']}%"
        )