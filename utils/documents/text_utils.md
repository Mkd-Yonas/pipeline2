# text_utils.py

## What it does
Provides a single text normalization function used across pipeline stages before any filtering, deduplication, or token counting. Ensures that downstream modules receive clean, consistently formatted strings.

## Functions

### `normalize_text(text)`

Applies the following transformations in order:

| Step | Operation | Detail |
|---|---|---|
| 1 | Null check | Returns `None` if input is `None` |
| 2 | Type coercion | Converts non-string input to `str` |
| 3 | Strip | Removes leading and trailing whitespace |
| 4 | Empty check | Returns `None` if text is empty after strip |
| 5 | Whitespace collapse | Replaces all whitespace sequences (spaces, tabs, newlines) with a single space via `re.sub(r"\s+", " ", text)` |
| 6 | Length check | Returns `None` if fewer than 10 characters after normalization |

**Returns:** Normalized string, or `None` if the text is invalid or too short.

## Notes
- The 10-character minimum is a hard lower bound — documents shorter than this are discarded before any further processing
- Whitespace collapse flattens multi-line text into a single line — this is intentional for pipeline consistency but removes original formatting
- The function does not modify Unicode characters, punctuation, or HTML — those are handled by stage-specific filters (e.g., `trafilatura` in Stage D, `toxicity_filter.py` in Stage E)
