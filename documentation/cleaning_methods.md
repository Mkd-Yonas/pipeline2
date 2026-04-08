# Cleaning Methods

Detailed docs:
- Quality filter: [`module/core/documents/quality_filter.md`](../module/core/documents/quality_filter.md)
- Toxicity filter: [`module/core/documents/toxicity_filter.md`](../module/core/documents/toxicity_filter.md)
- Boilerplate removal: trafilatura (called within quality_filter.py)

## Pipeline Order (Stage 1)

```
normalized JSONL
    → Quality Filter      (8 rules, heuristic)
    → Language Filter     (FastText + langdetect fallback)
    → Toxicity Filter     (regex-based PII + profanity)
    → data/middle/
```

## Quality Filter Rules

| Rule | Threshold |
|------|-----------|
| Length | 200 – 1,000,000 chars |
| Lorem ipsum | match → reject |
| Digit ratio | > 30% → reject |
| Punctuation ratio | > 25% → reject |
| Repeated line ratio | > 20% → reject |
| URL density | > 5 per 100 words → reject |
| Bullet ratio | > 90% → reject |
| HTML ratio | > 10% → reject |

## Toxicity / PII

| Type | Action |
|------|--------|
| Korean resident number | Document removed |
| Credit card number | Document removed |
| Korean phone | Redacted → [PHONE] |
| Email | Redacted → [EMAIL] |
| Profanity (EN/KO) | Document removed |
| Spam keywords (EN/KO) | Document removed |

## Rejection Counts

Evidence: `evidence/reports/stage1_reports/{dataset}.json`
Fields: `quality`, `lang_low`, `toxic`
