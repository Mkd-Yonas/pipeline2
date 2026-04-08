# Token Counting Method

Detailed doc: [`module/stage2/documents/tokenizer_counter.md`](../module/stage2/documents/tokenizer_counter.md)

## Tokenizer

- Model: `keural_tokenizer` (SentencePiece)
- Path: `tokenizer/keural_tokenizer.model`
- HuggingFace: `mkd-ai/keural-tokenizer`

## Rules

- Only the Keural tokenizer is used for all token counting. No estimates from file size or other tokenizers.
- Tokenization failure raises immediately — no fallback.
- Token count is measured per document in Stage 2.

## Aggregation

| Level | Storage |
|-------|---------|
| Per document | `data/metadata/document_meta_*.jsonl` → `token_count` |
| Per dataset | `data/metadata/dataset_meta.jsonl` → `total_tokens` |
| Per domain | `evidence/reports/stage2/stage2_report.jsonl` → `domain_tokens` |
| Overall | `QuotaController.total_tokens` |
