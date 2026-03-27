# resourcemonitor.py

## What it does
Lightweight CPU and memory usage monitor using `psutil`. Snapshots system resource usage at a point in time and saves it to a log file. Called at stage boundaries to track resource consumption during the pipeline.

## Class: ResourceMonitor

### Methods

| Method | Description |
|---|---|
| `collect()` | Returns current CPU % and memory % as a dict |
| `log(prefix)` | Collects stats, prints to terminal, and saves to `logs/resource/{prefix}.json` with KST timestamp |

### Log Format
```json
{
  "timestamp": "2026-03-25T13:18:44.000+09:00",
  "cpu": 42.3,
  "memory": 67.1
}
```

## Notes
- `psutil.cpu_percent(interval=None)` returns the CPU usage since the last call — not a blocking measurement
- One JSON file per prefix (e.g. `STAGE1.json`) — each call overwrites the previous snapshot
- Does not track disk I/O or GPU usage
