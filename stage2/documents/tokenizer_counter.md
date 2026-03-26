# tokenizer_counter.py

## What it does
Wraps the SentencePiece tokenizer to count tokens per document in Stage 2. No fallback — if the tokenizer fails to load or encode, the process raises immediately. This is intentional: a silent fallback (e.g., whitespace split) would produce inaccurate token counts that corrupt quota tracking.

## Class: TokenCounter

### Constructor Parameters

| Parameter | Default | Description |
|---|---|---|
| `tokenizer_path` | `"tokenizer/keural_tokenizer.model"` | Path to the SentencePiece model file |

Raises `RuntimeError` on load failure. Raises `ValueError` if path is empty or None.

### Methods

| Method | Description |
|---|---|
| `count(text)` | Returns the number of tokens in the text. Returns 0 for empty input. Raises `RuntimeError` on tokenization failure |

## Design: No Fallback

If the tokenizer fails, `TokenCounter` raises instead of falling back to a simpler method. Reasons:

- Token counts feed directly into quota tracking — wrong counts silently distort dataset composition
- A whitespace-based fallback would produce ~3–5x different counts depending on language
- Failing loudly surfaces the real problem (missing model file, corrupted tokenizer) immediately

## Tokenizer: keural_tokenizer
The pipeline uses `keural_tokenizer.model`, a SentencePiece model specifically trained for Korean/English mixed text. This is the **only tokenizer used across the entire pipeline** for token counting — confirmed in `stage2/tokenizer_counter.py`. The model file must exist at `tokenizer/keural_tokenizer.model` relative to the working directory, otherwise the process raises on startup.

## Notes
- One `TokenCounter` instance is created per bucket worker — the SentencePiece model is loaded once per process
- `count()` encodes the full text and returns `len(encoded)` — no truncation or sampling
