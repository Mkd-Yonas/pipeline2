# Dataset Audit Report

## Audit Evidence Locations

| Audit Type | Location |
|------------|----------|
| Source audit (download metadata) | `data/raw_meta/{dataset}.json` |
| Cleaning audit (stage1 filter counts) | `evidence/reports/stage1_reports/{dataset}.json` |
| Dedup audit (exact/near dup counts) | `evidence/reports/stage2/stage2_report.jsonl` |
| Metadata audit (structural validation) | `module/stage2/auditor.py` — audit_fail count in stage2_report |
| Full audit summary | `evidence/reports/audit/dataset_audit.json` |
| Sample quality review | `logs/sample_reviews/sample_review_YYYY-MM-DD.json` |

## Stage 2 Audit Summary (latest)

See `evidence/reports/audit/dataset_audit.json`:
- Total input: 4,535,137
- Final docs: 4,327,339
- Removed: 207,798 (4.6%)

## Auditor Validation Rules

Implemented in `module/stage2/auditor.py`:

| Check | Criteria |
|-------|----------|
| Required fields | id, domain, text, char_count, tokens_count |
| Text type | non-empty string |
| UTF-8 encoding | encodes without error |
| char_count integrity | doc["char_count"] == len(text) |
| Token count | tokens_count > 0 |
| Repetition ratio | most frequent char < 30% of total |
| Entropy | Shannon entropy ≥ 3.0 |
| Vocabulary diversity | unique words / total words ≥ 20% |

## Final Release Audit

Run `python scripts/final_report.py` to generate `evidence/reports/audit/full_audit.json`.
No final release without passing audit.
