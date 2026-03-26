# downloader.py

## What it does
HuggingFace streaming downloader. Loads datasets via the `datasets` library and saves the dataset card (README) and metadata locally. Currently superseded by the `snapshot_download` approach in `run_rawdownloader.py` and is not directly called in the active pipeline.

## Key Methods

| Method | Description |
|---|---|
| `load_dataset(source_config)` | Loads a HuggingFace dataset, either fully or as a stream depending on config |
| `raw_info(source_config, save_dir)` | Builds a metadata dict (filename, URL, start time, etc.) |
| `download_dataset_card(source_config, save_dir)` | Downloads the dataset README.md from HuggingFace and saves it locally |
| `flush(source_config, save_dir)` | Serializes raw_info to a JSON file on disk |

## Required Config Fields
```yaml
hf_name: "allenai/c4"
config: "ko"
split: "train"
field: "text"
domain: "korean"
streaming: true
url: "https://huggingface.co/datasets/allenai/c4"
```

## Notes
- `cache_dir` is fixed to `data/hf_cache`
- `streaming=true` processes documents sequentially without loading the full dataset into memory
- The active pipeline uses `snapshot_download` (run_rawdownloader.py) instead of this class
