# Contributing

Corrections and new open data are welcome. Open an issue or a pull request.

## What can be included

- Only data in the public domain or under CC0, CC BY or CC BY-SA. Not NonCommercial, NoDerivatives, ODbL, or "free to use" without a license.
- Every source needs its maker, address, license and exact version (a commit, version number, date or checksum).
- Anything made with a share-alike text is share-alike too, including links and word positions that hold none of its words.
- Keep a source's content and labels as the source gives them. If you disagree with something, say so in [REVIEW.md](REVIEW.md).
- Say how links were made: `automatic`, `ai`, `human`, or `published` by the source.
- Data files go into a release, never into git. Every file must be smaller than 50 MB.
- No application code, private data, keys or personal details.

## Correcting a description

1. Edit `catalog/datasets.json`.
2. Run `python3 tools/build_catalog.py build`.
3. Run the two checks below.

## Adding a release

The maintainer publishes releases. A published release is never changed; a correction is a new release with a new number.

1. Publish the release under a new tag that ends in `-v` and a number, with its data files, `manifest.tsv`, `manifest.json`, `ATTRIBUTION.md` and `LICENSES.txt`.
2. Run `python3 tools/build_catalog.py fetch`.
3. Download the release's packs and those of the other releases, and run `python3 tools/build_catalog.py facts --packs FOLDER`. Skip this for models.
4. Describe it in `catalog/datasets.json`. [docs/CATALOG.md](docs/CATALOG.md) explains the fields; an existing dataset makes a good example.
5. Record the license of the release and of each new source in `catalog/licenses.json`, from what the source itself says, with the address and the date. Never copy it from our own labels.
6. Link to it in `README.md`.
7. If a channel should point at it, update the channel file as the README describes, with its `licenses`.
8. Run `python3 tools/build_catalog.py build` and the checks.

## Compilers

A program that makes a pack from its source goes into a folder of its own under `tools/`, as [`tools/hexapla`](docs/HEXAPLA.md) does. It pins the source by commit and checksums, gives the same files byte for byte when run twice, writes outside git, and has tests that run offline on a small excerpt.

## Checks

```sh
python3 tools/validate_catalog.py --strict
python3 -m unittest discover -s tests
```

Both take a few seconds and need no network. Every bug fixed needs a test that fails without the fix. To show that the validator catches a new kind of mistake, add a case to `tests/fixtures/bad/cases.json`: the edits to make to `tests/fixtures/good`, and the codes the validator must report.

## Septuagint publication hold

Do not publish new data containing the lxx-morph Septuagint layer until its licensing is clarified. See REVIEW.md. Existing releases remain available.
