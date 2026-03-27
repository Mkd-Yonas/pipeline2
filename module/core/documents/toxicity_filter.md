# toxicity_filter.py

## What it does
PII removal and toxicity filtering module used in Stage 1. Detects and removes documents containing personal information or toxic content using regex-based pattern matching. No ML model is used — purely rule-based.

## PII Handling

| PII Type | Pattern | Action |
|---|---|---|
| Korean resident number | `\d{6}-[1-4]\d{6}` | Remove entire document |
| Credit card number | `\d{4}[-\s]\d{4}[-\s]\d{4}[-\s]\d{4}` | Remove entire document |
| Korean phone number | `01[016789]-\d{3,4}-\d{4}` | Redact → `[PHONE]` |
| Email address | standard email regex | Redact → `[EMAIL]` |

## Toxic Pattern Categories

| Category | Examples |
|---|---|
| English profanity | fuck, shit, bitch, asshole, bastard, cunt, retard, etc. |
| Korean profanity | 씨발, 병신, 좆, 개새끼, 지랄, etc. |
| English spam | click here, buy now, free money, get rich quick, etc. |
| Korean spam | 무료체험, 대출, 카지노, 바카라, etc. |
| Repeated characters | Any single character repeated 6+ times |

## Class: ToxicFilter

`toxicity_filter(text)` — Main entry point. Truncates text to 512 chars, runs `is_toxic()` then `remove_pii()`. Returns `(is_toxic: bool, score: float)`.

## Notes
- `retard`, `idiot`, `moron`, `stupid` are in the toxic list — these cause false positives on normal English web text and may need to be reconsidered
- URL pattern (`https?://`) and HTML anchor pattern (`<a href=...>`) are present in TOXIC_PATTERNS but should not be there — these are not toxic content
- The original ML-based implementation using `better_profanity` and `Korcen` is commented out
- `badword_filter()` exists for interface compatibility but always returns `True` (unused)
