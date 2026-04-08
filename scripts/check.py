import os
import json
import glob
import random
import re
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta

from module.core.language_filter import LanguageFilter

SHARDS_ROOT = "data/stage2/shards2"
DOMAINS = ["code", "english", "korean", "science"]

FILES_PER_DOMAIN = 8
LINES_PER_FILE = 300
MAX_OTHER_EXAMPLES = 20
RANDOM_SEED = 42

KST = timezone(timedelta(hours=9))

random.seed(RANDOM_SEED)

# =========================
# Spam patterns
# =========================
SPAM_PATTERNS = [
    re.compile(r"(click here|buy now|limited offer|act now|free money|get rich quick)", re.IGNORECASE),
    re.compile(r"(무료체험|지금가입|즉시지급|당첨|클릭하세요|대출|카지노|바카라)", re.IGNORECASE),
    re.compile(r"(.)\1{9,}"),  # 10번 이상 반복 문자
]


def find_jsonl_files(domain_dir):
    return glob.glob(os.path.join(domain_dir, "**", "*.jsonl"), recursive=True)


def sample_lines_from_file(fp, max_samples):
    samples = []
    seen = 0

    try:
        with open(fp, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                seen += 1
                if len(samples) < max_samples:
                    samples.append(line)
                else:
                    j = random.randint(1, seen)
                    if j <= max_samples:
                        samples[j - 1] = line
    except Exception as e:
        print(f"[WARN] read fail: {fp} | {e}")

    parsed = []
    for line in samples:
        try:
            parsed.append(json.loads(line))
        except Exception:
            continue

    return parsed, seen


def detect_lang_on_samples(samples, lang_filter, skip_code=False):
    stats = Counter()
    other_examples = []

    for obj in samples:
        text = obj.get("text", "")
        if not text:
            stats["empty_text"] += 1
            continue

        if skip_code:
            stats["skipped_code_domain"] += 1
            continue

        try:
            lang, conf = lang_filter.detect_language(text)
        except Exception:
            stats["detect_error"] += 1
            continue

        if lang == "ko":
            stats["ko"] += 1
        elif lang == "en":
            stats["en"] += 1
        else:
            stats["other"] += 1
            if len(other_examples) < MAX_OTHER_EXAMPLES:
                other_examples.append({
                    "lang": lang,
                    "conf": round(conf, 4),
                    "preview": text[:200].replace("\n", " ")
                })

    return stats, other_examples


def check_spam(text):
    for pat in SPAM_PATTERNS:
        if pat.search(text):
            return True
    return False


def check_repeated_content(text):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if len(lines) < 5:
        return False
    unique_ratio = len(set(lines)) / len(lines)
    return unique_ratio < 0.3


def check_broken_encoding(text):
    replacement_chars = text.count("\ufffd") + text.count("▯")
    if len(text) == 0:
        return False
    return (replacement_chars / len(text)) > 0.02


def quality_check_samples(samples):
    stats = Counter()
    spam_examples = []
    repeated_examples = []
    broken_examples = []

    for obj in samples:
        text = obj.get("text", "")
        if not text:
            continue

        if check_spam(text):
            stats["spam"] += 1
            if len(spam_examples) < 3:
                spam_examples.append(text[:200].replace("\n", " "))

        if check_repeated_content(text):
            stats["repeated_content"] += 1
            if len(repeated_examples) < 3:
                repeated_examples.append(text[:200].replace("\n", " "))

        if check_broken_encoding(text):
            stats["broken_encoding"] += 1
            if len(broken_examples) < 3:
                broken_examples.append(text[:200].replace("\n", " "))

    return stats, spam_examples, repeated_examples, broken_examples


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", action="store_true", help="Save results to logs/sample_reviews/")
    args = parser.parse_args()

    lang_filter = LanguageFilter("lid.176.bin")
    timestamp = datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S KST")
    all_results = {"timestamp": timestamp, "domains": {}}

    for domain in DOMAINS:
        domain_dir = os.path.join(SHARDS_ROOT, domain)
        if not os.path.exists(domain_dir):
            print(f"\n[SKIP] no domain dir: {domain_dir}")
            continue

        all_files = find_jsonl_files(domain_dir)
        if not all_files:
            print(f"\n[SKIP] no jsonl files: {domain_dir}")
            continue

        picked_files = random.sample(all_files, min(FILES_PER_DOMAIN, len(all_files)))

        print("\n" + "=" * 80)
        print(f"[DOMAIN] {domain}")
        print(f"[INFO] total shard files: {len(all_files)}")
        print(f"[INFO] picked shard files: {len(picked_files)}")

        domain_samples = []
        total_seen_lines = 0

        for fp in picked_files:
            samples, seen = sample_lines_from_file(fp, LINES_PER_FILE)
            domain_samples.extend(samples)
            total_seen_lines += seen

        # Language check
        lang_stats, other_examples = detect_lang_on_samples(
            domain_samples, lang_filter, skip_code=(domain == "code")
        )

        # Quality checks
        quality_stats, spam_ex, repeated_ex, broken_ex = quality_check_samples(domain_samples)

        print(f"[INFO] approx scanned lines: {total_seen_lines}")
        print(f"[INFO] sampled docs: {len(domain_samples)}")
        print(f"[LANG] {dict(lang_stats)}")
        print(f"[QUALITY] spam={quality_stats['spam']} | repeated={quality_stats['repeated_content']} | broken_encoding={quality_stats['broken_encoding']}")

        if domain != "code":
            valid = lang_stats["ko"] + lang_stats["en"] + lang_stats["other"]
            if valid > 0:
                print(
                    f"[RATIO] ko={lang_stats['ko']/valid*100:.2f}% | "
                    f"en={lang_stats['en']/valid*100:.2f}% | "
                    f"other={lang_stats['other']/valid*100:.2f}%"
                )

        if other_examples:
            print("\n[OTHER LANG EXAMPLES]")
            for i, ex in enumerate(other_examples, 1):
                print(f"  {i}. lang={ex['lang']} conf={ex['conf']} | {ex['preview'][:100]}")

        domain_result = {
            "total_shard_files": len(all_files),
            "picked_files": len(picked_files),
            "approx_scanned_lines": total_seen_lines,
            "sampled_docs": len(domain_samples),
            "lang_stats": dict(lang_stats),
            "quality_stats": dict(quality_stats),
            "other_lang_examples": other_examples[:5],
            "spam_examples": spam_ex,
            "repeated_examples": repeated_ex,
            "broken_encoding_examples": broken_ex,
        }
        all_results["domains"][domain] = domain_result

    if args.save:
        out_dir = "logs/sample_reviews"
        os.makedirs(out_dir, exist_ok=True)
        date_str = datetime.now(KST).strftime("%Y-%m-%d")
        out_path = os.path.join(out_dir, f"sample_review_{date_str}.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(all_results, f, ensure_ascii=False, indent=2)
        print(f"\n[SAVED] {out_path}")

    print("\nDONE")


if __name__ == "__main__":
    main()
