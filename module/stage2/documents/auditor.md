# auditor.py

## What it does
Document quality validator for Stage 2. Runs after normalization and tokenization to ensure every document entering the deduplication and sharding step meets minimum structural and semantic quality requirements.

## Class: Auditor

### Validation Pipeline (applied in order, first failure = rejected)

| # | Check | Criteria |
|---|---|---|
| 1 | Required fields | `id`, `domain`, `text`, `char_count`, `tokens_count` must all be present |
| 2 | Text type | `text` must be a non-empty string |
| 3 | UTF-8 encoding | Text must encode without UnicodeError |
| 4 | char_count integrity | `doc["char_count"]` must equal `len(text)` exactly |
| 5 | Token count | `tokens_count` must be > 0 |
| 6 | Repetition ratio | Most frequent character must be < 30% of total characters |
| 7 | Entropy | Shannon entropy of character distribution must be ≥ 3.0 |
| 8 | Vocabulary diversity | Unique word ratio must be ≥ 20% (only checked if doc has ≥ 20 words) |

### Internal Methods

| Method | Description |
|---|---|
| `_repetition_ratio(text)` | Ratio of most common character to total characters |
| `_low_entropy(text)` | Samples up to 2,000 characters, computes Shannon entropy. Returns True if entropy < 3.0 |
| `_low_diversity(text)` | Returns True if unique words / total words < 0.2 |

## Notes
- `char_count` integrity check ensures upstream normalization did not corrupt metadata
- Entropy sampling uses step-based downsampling for long texts — not a random sample
- Documents with fewer than 20 words skip the diversity check
