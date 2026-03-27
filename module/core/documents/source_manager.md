# source_manager.py

## What it does
Loads and validates `datasets.yaml` at pipeline startup. Provides a simple interface to list or retrieve individual dataset source configs. Acts as a gatekeeper — the pipeline will not start if any source is missing required fields.

## Class: SourceManager

### Methods

| Method | Description |
|---|---|
| `__init__(config_path)` | Loads YAML, validates all sources. Raises `FileNotFoundError` or `ValueError` on failure |
| `list_sources()` | Returns all dataset configs as a dict |
| `get_source(name)` | Returns config for a single dataset by name, or None if not found |

### Required Fields per Source
Every dataset entry in `datasets.yaml` must have:
```
hf_name, config, split, field, domain, streaming
```

### Example
```python
sm = SourceManager("config/datasets.yaml")
src = sm.get_source("openwebtext")
# → {"hf_name": "...", "config": null, "split": "train", ...}
```

## Notes
- Validation runs at init — pipeline fails fast if config is malformed
- Does not handle AI Hub sources (`ai_hub.yaml` is loaded separately)
