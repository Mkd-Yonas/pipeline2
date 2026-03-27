# language_filter.py

## What it does
Language detection module using FastText as the primary model with `langdetect` as a fallback. Used in Stage 1 to filter out documents that do not match the expected language of their source dataset.

## Class: LanguageFilter

### Detection Logic

1. **Sampling** — If text is longer than 300 characters, a random 200-character window is sampled instead of using the full text. This reduces inference time significantly for long documents.
2. **Cleaning** — Newlines and tabs are replaced with spaces before passing to the model.
3. **FastText prediction** — Returns language label (e.g. `ko`, `en`) and confidence score.
4. **Fallback** — If FastText fails, `langdetect` is used. Confidence is set to `0.5` on fallback.

### Methods

| Method | Description |
|---|---|
| `detect_language(text)` | Returns `(lang, confidence)` using FastText with langdetect fallback |
| `fallback(text)` | Runs langdetect directly, returns language string or `"unknown"` |

## Notes
- FastText model path is passed at init — expected to be `lid.176.bin` (supports 176 languages)
- Sampling is intentional: using the full text is unnecessary for language detection and slows down processing
- `"unknown"` is returned when both FastText and langdetect fail
