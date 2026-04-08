# Weekly Progress Report

Daily reports (auto-generated per dataset completion): `logs/daily_reports/report_YYYY-MM-DD.txt`

Run manually:
```bash
python scripts/daily_report.py --save
```

## Report Contents

Each report covers:
- Stage 0: download status per dataset
- Stage 0.5: normalization stats
- Stage 1: filter breakdown (quality / lang_low / toxic) per dataset
- Stage 2: dedup stats, token progress per domain (with progress bar)
- Language filter summary: Stage1 lang_low + upload post-processing filtered tokens/rows
- Upload correction: tokens adjusted for post-processing language filter

## Token Progress (as of latest report)

See `logs/daily_reports/` for latest figures.

## Known Issues Logged

- Language filter bug in early runs caused non-English docs to pass Stage 1 for english domain
- Upload post-processing (`english_filter=True`) applied retroactively — 40.89B tokens filtered at upload time
- arxiv (science): ~99.5% quality rejection due to LaTeX source format (punct ratio exceeded)
