# Final Release Report

Status: **IN PROGRESS** — to be completed when pipeline reaches 500B token target.

## Checklist

- [ ] All domain quotas met (English 175B / Korean 175B / Code 75B / Science 75B)
- [ ] `python scripts/final_report.py` executed → `evidence/reports/audit/full_audit.json` generated
- [ ] `python scripts/run_generate_charts.py` executed → all charts updated
- [ ] `python scripts/check.py --save` executed → sample review logged
- [ ] HuggingFace upload completed for all domains
- [ ] README on HuggingFace updated with final token statistics
- [ ] All logs archived

## How to Generate

```bash
python scripts/final_report.py
```

Output: `evidence/reports/audit/full_audit.json`

## Evidence Locations

| Item | Location |
|------|----------|
| Source registry | `docs/source_discovery.md` |
| Cleaning reports | `evidence/reports/stage1_reports/` |
| Dedup reports | `evidence/reports/stage2/stage2_report.jsonl` |
| Audit summary | `evidence/reports/audit/full_audit.json` |
| Charts | `evidence/charts/` |
| Daily reports | `logs/daily_reports/` |
| Sample reviews | `logs/sample_reviews/` |
