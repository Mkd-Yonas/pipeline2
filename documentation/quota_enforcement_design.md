# Quota Enforcement Design

Detailed doc: [`module/stage2/documents/quota_controller.md`](../module/stage2/documents/quota_controller.md)

## Token Targets

| Domain | Target |
|--------|--------|
| English | 175,000,000,000 |
| Korean | 175,000,000,000 |
| Code | 75,000,000,000 |
| Science | 75,000,000,000 |
| **Total** | **500,000,000,000** |

Config: `config/pipeline_config.yaml` → `domains`

## Enforcement Flow

1. `run_pipeline.py` initializes `QuotaController` from config
2. Previous run state restored from `evidence/reports/stage2/stage2_report.jsonl`
3. Before each dataset: `quota.is_full(domain)` → skip if full
4. After Stage 2 completes: `quota.update(domain, tokens)` with actual token counts
5. `quota.is_all_full()` → pipeline stops

## Soft Warnings

Printed to stdout at: 50% / 75% / 90% / 95% / 100% per domain.
Each threshold fires exactly once per run.

## Hard Limits

`is_full()` returns True once domain tokens ≥ target.
No silent overflow — full domains are skipped entirely.
