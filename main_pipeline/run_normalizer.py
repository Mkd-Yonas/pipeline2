import os
from tqdm import tqdm
from datetime import datetime, timezone, timedelta
import json

from module.core.source_manager import SourceManager
from module.core.filenorm import NormalizeCheckpoint


def load_jsonl_stream(path):
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def get_line_count(path):
    if not os.path.exists(path):
        return 0
    with open(path, "r", encoding="utf-8") as f:
        return sum(1 for _ in f)


def run_normalizer(quota):

    print("\n===== NORMALIZATION START =====\n")

    source_manager = SourceManager("config/datasets.yaml")
    sources = source_manager.list_sources()
    checkpoint = NormalizeCheckpoint()

    for name, source in sources.items():
        domain = source.get("domain")

        if quota.is_full(domain):
            continue

        safe_name = name.replace("/", "_")

        raw_path = f"data/raw/{name}/{safe_name}.jsonl"
        output_dir = "data/normalized"
        os.makedirs(output_dir, exist_ok=True)

        output_path = f"{output_dir}/{safe_name}.jsonl"

        if not os.path.exists(raw_path):
            print(f"[SKIP] No raw data: {name}")
            continue

        # if os.path.exists(output_path) and not checkpoint.is_resume(name):
        #     print(f"[SKIP] Already normalized: {name}")
        #     continue

        dataset = load_jsonl_stream(raw_path)

        file_lines = get_line_count(output_path)

        ckpt_idx, ckpt_doc_id = checkpoint.get(name)

        start_idx = max(ckpt_idx, file_lines)
        doc_id = max(ckpt_doc_id, file_lines)

        mode = "a" if os.path.exists(output_path) else "w"

        processed = 0
        with open(output_path, mode, encoding="utf-8") as f_out:

            for i, sample in enumerate(tqdm(dataset, desc=f"Normalizing {name}")):

                if i < start_idx:
                    continue

                text = sample.get(source["field"], None)

                if text is None:
                    continue

                KST = timezone(timedelta(hours=9))
                updated_at = datetime.now(KST).isoformat()

                doc = {
                    "doc_id": f"{safe_name}_{doc_id}",
                    "source_name": name,
                    "domain": source.get("domain"),
                    "language": source.get("language"),
                    "title": sample.get("title"),
                    "text": text,
                    "url": sample.get("url"),
                    "license": source.get("license"),
                    "timestamp": updated_at,
                    "raw_path": raw_path,
                    "processing_version": "v2"
                }

                f_out.write(json.dumps(doc, ensure_ascii=False) + "\n")

                doc_id += 1
                processed += 1

                if processed % 1000 == 0:
                    checkpoint.save(name, i, doc_id)

                if processed >= 50000:
                    print(f"[STOP] {name} reached 100k chunk")
                    break

        checkpoint.save(name, i, doc_id)

        print(f"[NORMALIZED] {name} → {doc_id} docs")

    print("\n===== NORMALIZATION COMPLETE =====\n")


if __name__ == "__main__":
    run_normalizer(quota=None)