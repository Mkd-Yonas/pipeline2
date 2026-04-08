# Filtering Thresholds

Detailed docs:
- [`module/core/documents/quality_filter.md`](../module/core/documents/quality_filter.md)
- [`module/core/documents/language_filter.md`](../module/core/documents/language_filter.md)

Config: [`config/pipeline_config.yaml`](../config/pipeline_config.yaml)

## Quality Filter Thresholds

| Rule | Threshold | Config key |
|------|-----------|------------|
| Min length | 200 chars | `quality_filter.min_chars` |
| Max length | 1,000,000 chars | `quality_filter.max_chars` |
| Digit ratio | 30% | hardcoded |
| Punctuation ratio | 25% | hardcoded |
| Repeated line ratio | 20% | hardcoded |
| URL density | 5 per 100 words | hardcoded |
| Bullet ratio | 90% | hardcoded |
| HTML ratio | 10% | hardcoded |

## Language Filter Thresholds

| Parameter | Value | Config key |
|-----------|-------|------------|
| Confidence threshold | 0.75 | `language_filter.confidence_threshold` |
| Primary detector | FastText (lid.176.bin) | `language_filter.primary` |
| Fallback detector | langdetect | `language_filter.fallback` |
| Sample size | 200 chars (random) | hardcoded |

## Deduplication Thresholds

| Parameter | Value |
|-----------|-------|
| MinHash similarity threshold | 0.85 |
| MinHash permutations | 128 |
| Shingle size | 3-gram (word) |
| Max shingles per doc | 10,000 |
