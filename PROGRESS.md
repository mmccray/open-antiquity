Job: /Users/masonmccray/miqra-review-tmp/queue-refill-0101/0102-oa-release-comparison/BRIEF.md

## Steps Done
- Initialized worktree inspection; verified existing checks (`validate_catalog.py`, `integrity/check.py`, `unittest`) pass.
- Step 1: Inspected `catalog/releases/*/manifest.tsv`, `integrity/readers.py`, `integrity/check.py`, `integrity/registry.json`, and local downloaded pack directories.
- Step 2: Implemented `tools/compare_releases.py` core: safe input resolution, zip/manifest path safety checks, checksum verification, split-pack discovery, and read-only record loading via `integrity/readers.py`.
- Step 3: Implemented `diff_catalog_and_manifests`, `diff_records`, `classify_change`, `needs_review_reasons`, `evaluate_integrity_flags`, and `stratified_sample`.
- Step 4: Implemented `build_report`, `render_markdown`, `main()` CLI in `tools/compare_releases.py`, updated `ALLOWED_PATHS` in `tools/validate_catalog.py`, and smoke-tested on `models-v1` vs `models-v2`.

## Current Step
- Step 5: Add offline fixture tests (`tests/test_compare_releases.py`) and document the command in `docs/CATALOG.md`.

## Steps Left
- Step 6: Run all tests, integrity gates, and local comparisons on available pairs of published/staged versions; write `JOB-REPORT.md` and `READY.json`.

## Decisions
- Kept `tools/open_antiquity.py` unchanged and exposed the CLI via `tools/compare_releases.py` to minimize changes to shared CLI files.
