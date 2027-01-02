Job: /Users/masonmccray/miqra-review-tmp/queue-refill-0101/0102-oa-release-comparison/BRIEF.md

## Steps Done
- Initialized worktree inspection; verified existing checks (`validate_catalog.py`, `integrity/check.py`, `unittest`) pass.
- Step 1: Inspected `catalog/releases/*/manifest.tsv`, `integrity/readers.py`, `integrity/check.py`, `integrity/registry.json`, and local downloaded pack directories.
- Step 2: Implemented `tools/compare_releases.py` core: safe input resolution, zip/manifest path safety checks, checksum verification, split-pack discovery, and read-only record loading via `integrity/readers.py`.
- Step 3: Implemented `diff_catalog_and_manifests`, `diff_records`, `classify_change`, `needs_review_reasons`, `evaluate_integrity_flags`, and `stratified_sample`.

## Current Step
- Step 4: Implement deterministic JSON & Markdown report writers, CLI `main()`, thin `open_antiquity.py` subcommand, and `validate_catalog.py` `ALLOWED_PATHS` update.

## Steps Left
- Step 5: Add offline fixture tests (`tests/test_compare_releases.py`) and documentation.
- Step 6: Run all tests, integrity gates, and local comparisons on available pairs of published/staged versions; write `JOB-REPORT.md` and `READY.json`.

## Decisions
- Exit codes: 0 = clean (no integrity flags), 2 = integrity failure flags detected, 1 = input/checksum/path error.
- Stratified sample uses fixed seed (default 20270102) and round-robin across streams so small streams are represented.
