Job: /Users/masonmccray/miqra-review-tmp/queue-refill-0101/0102-oa-release-comparison/BRIEF.md

## Steps Done
- Initialized worktree inspection; verified existing checks (`validate_catalog.py`, `integrity/check.py`, `unittest`) pass.
- Step 1: Inspected `catalog/releases/*/manifest.tsv`, `integrity/readers.py`, `integrity/check.py`, `integrity/registry.json`, and local downloaded pack directories.

## Current Step
- Step 2: Implement `tools/compare_releases.py` core (safe input loading, checksums, path checks, catalog/manifest diff, split-pack reader loading).

## Steps Left
- Step 3: Implement record diffing, duplicate detection, categorization, integrity failure flags, needs-review extraction, and reproducible stratified sampling.
- Step 4: Implement deterministic JSON & Markdown report writers, CLI, and `validate_catalog.py` `ALLOWED_PATHS` update.
- Step 5: Add offline fixture tests (`tests/test_compare_releases.py`) and documentation.
- Step 6: Run all tests, integrity gates, and local comparisons on available pairs of published/staged versions; write `JOB-REPORT.md` and `READY.json`.

## Decisions
- Reuse `integrity/readers.py` (and `english`, `hebrew_dictionary`, `peshitta` modules) plus `tools/oalib.py` for all format parsing, checksums, and safe filenames.
- Implement the main tool in `tools/compare_releases.py` and keep any `tools/open_antiquity.py` integration minimal.
