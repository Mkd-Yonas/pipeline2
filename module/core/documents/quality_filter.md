# quality_filter.py

## What it does
Document quality filtering module used in Stage 1. Removes low-quality documents — spam, boilerplate, navigation menus, placeholder content, and anything not useful for training. Also includes optional boilerplate extraction via `trafilatura`.

## Class: QualityFilter

### Filter Criteria (applied in order, first failure = rejected)

| # | Filter | Threshold | Removes |
|---|---|---|---|
| 1 | Length | 200 – 1,000,000 chars | Too short (menus, labels) or too long (DB dumps) |
| 2 | Lorem ipsum | exact match | Placeholder content |
| 3 | Digit ratio | ≤ 30% | Phone directories, financial raw data |
| 4 | Punctuation ratio | ≤ 25% | Symbol art, spam |
| 5 | Repeated lines | ≤ 20% | Template HTML, boilerplate |
| 6 | URL density | ≤ 5 per 100 words | Link farms, SEO spam |
| 7 | Bullet ratio | ≤ 90% | Pure list/navigation pages |
| 8 | HTML ratio | ≤ 10% | Insufficiently cleaned web pages |

### Additional Methods (not part of main `keep()` pipeline)

| Method | Description |
|---|---|
| `remove_boilerplate(text)` | Uses `trafilatura` to extract main content from HTML. Only runs if HTML tags are detected |
| `repetition_ratio(text)` | Computes ratio of repeated word-level 3-grams. Capped at 1,000 tokens |
| `is_repetitive(text)` | Returns True if `repetition_ratio > 0.2` |
| `low_entropy(text)` | Shannon entropy on character distribution. Returns True (low quality) if entropy < 3.5 |
| `markup_ratio(text)` | HTML tag character ratio (same as html_ratio but uses instance variable pattern) |

## Notes
- `repetition_ratio`, `low_entropy`, `has_boilerplate` are implemented but not called in the main `keep()` method — available for future use
- `_is_template()` (SimHash-based near-duplicate detection) is commented out
- `trafilatura` boilerplate removal only activates for documents containing `<html`, `<body`, or `<div` tags
