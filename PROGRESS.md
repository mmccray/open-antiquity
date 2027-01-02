Job: /Users/masonmccray/miqra-review-tmp/queue-refill-0101/0102-oa-release-comparison/BRIEF.md

## Steps Done
- Initialized worktree inspection; verified existing checks (`validate_catalog.py`, `integrity/check.py`, `unittest`) pass.
- Step 1: Inspected `catalog/releases/*/manifest.tsv`, `integrity/readers.py`, `integrity/check.py`, `integrity/registry.json`, and local downloaded pack directories.
- Step 2: Implemented `tools/compare_releases.py` core: safe input resolution, zip/manifest path safety checks, checksum verification, split-pack discovery, and read-only record loading via `integrity/readers.py`.
- Step 3: Implemented `diff_catalog_and_manifests`, `diff_records`, `classify_change`, `needs_review_reasons`, `evaluate_integrity_flags`, and `stratified_sample`.
- Step 4: Implemented `build_report`, `render_markdown`, `main()` CLI in `tools/compare_releases.py`, updated `ALLOWED_PATHS` in `tools/validate_catalog.py`.
- Step 5: Added offline fixture tests in `tests/test_compare_releases.py` (5/5 passing) and documented the tool in `docs/CATALOG.md`.
- Step 6: Ran `compare_releases.py` on `models-v1` vs `models-v2`, `atlas-levant-v1` vs `atlas-levant-v2`, and `linked-v1` vs `linked-v2`; ran `validate_catalog.py` (0 errors, 1 `job-file` warning for `PROGRESS.md`), `integrity/check.py`, and all 174 unit tests (`OK`).

## Current Step
- Done.

## Steps Left
- None.

## Decisions
- Cross-pack identical shared records (such as `source` rows repeated across split packs) are deduplicated cleanly; within-pack duplicates or conflicting cross-pack duplicates are flagged as `ambiguous-duplicate`.
