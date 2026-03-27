# quota_controller.py

## What it does
Tracks accumulated token counts per domain and compares them against target quotas loaded from `pipeline_config.yaml`. Prints milestone warnings as each domain approaches its target, and reports whether the full quota has been met after Stage 2 completes.

## Class: QuotaController

### Constructor Parameters

| Parameter | Description |
|---|---|
| `targets` | Dict of `{domain: target_token_count}` loaded from pipeline config |

### Methods

| Method | Description |
|---|---|
| `update(domain, tokens)` | Adds tokens to the domain's running total and triggers warning checks |
| `is_full(domain)` | Returns True if the domain has reached or exceeded its token target |
| `is_all_full()` | Returns True if every domain in targets has reached its quota |
| `summary()` | Prints a formatted table of current vs target tokens and completion ratio per domain |
| `to_dict()` | Exports current state as a dict — used for checkpointing |
| `load_state(state)` | Restores accumulated token counts from a previously exported dict |

### Internal Methods

| Method | Description |
|---|---|
| `_check_warning(domain)` | Fires a console warning when a domain crosses 50%, 75%, 90%, 95%, or 100% of its target. Each threshold prints at most once per run |

## Warning Levels

```
50% → 75% → 90% → 95% → 100%
```

Each threshold triggers exactly once per domain per run. Already-triggered levels are tracked in `self.triggered`.

## Notes
- Domains not present in `targets` are tracked in `domain_tokens` but never trigger warnings or quota checks
- `load_state()` restores token counts but does NOT restore triggered warning levels — warnings may re-fire after a resume
- `QuotaController` does not enforce hard stops — it reports and warns only. Actual filtering decisions are made upstream
- Token counts fed into this class come from the per-bucket aggregation in `run_bucket_stage()`, not from real-time streaming
