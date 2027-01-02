# The catalog

[`catalog/catalog.json`](../catalog/catalog.json) describes every dataset published in this repository. A program can read it from one address:

```text
https://raw.githubusercontent.com/mmccray/open-antiquity/main/catalog/catalog.json
```

The channel files, manifests and releases are not affected by it. Apps that read a channel need no change.

## Command-line tool

`tools/open_antiquity.py` needs Python 3.9 or later. Run it from a copy of this repository.

| Command | What it does |
|---|---|
| `list [--category NAME]` | One line for each dataset: id, category, size, licenses, title |
| `show ID` | Edition, coverage, licenses, credits, sources, links and files of one dataset |
| `download ID` | Downloads the dataset to `open-antiquity-data/ID/` and checks every file |
| `verify ID` | Checks files already downloaded; no network |

`download` and `verify` take `--file NAME` for a single file (may be repeated) and `--dest FOLDER`. `download` also takes `--unpack`, which unpacks `.xz` files and checks the result, and `--force`, which replaces a file that differs from the published one. A file appears under its own name only after its size and SHA-256 are right, and files that are already right are not downloaded again. The tool stops with exit code 1 if anything is wrong.

### Comparing two versions

`tools/compare_releases.py` compares two versions of a dataset offline (by catalog ID, release tag, or local pack directory) and produces a deterministic JSON report (`--json-out`) and a readable Markdown review report (`--md-out`) with a reproducible stratified sample (`--seed`, `--sample-size`):

```sh
python3 tools/compare_releases.py models-v1 models-v2 --json-out /tmp/models.json --md-out /tmp/models.md
python3 tools/compare_releases.py linked-v1 linked-v2 --old-packs open-antiquity-data/linked-v1 --new-packs open-antiquity-data/linked-v2
```

It supports split packs, verifies checksums and archive path safety, never modifies input datasets, always surfaces records needing review, and exits with code `2` when integrity rules are violated (unexplained drops, hidden records, relabeling, license changes, or ambiguous duplicates) or `1` on checksum/path errors.

## Format

The top level holds `schema` (now `1`), `repository`, `datasets` and `excluded`. Readers ignore a schema they do not know and fields they do not know. New fields may be added without a new `schema`.

### A dataset

| Field | Meaning |
|---|---|
| `id` | Lower-case words and a version, such as `rashi-v1`. Never reused for something else |
| `title`, `description` | For people |
| `category` | `text`, `commentary`, `dictionary`, `alignment`, `models` or `maps` |
| `release`, `version`, `published`, `release_url` | Release tag, its number, its date and its page |
| `channel` | The channel that points at this release now, or `null` |
| `superseded_by` | Id of a newer dataset, or `null` |
| `edition` | The exact edition or editions the data was made from |
| `languages` | Language codes: `hbo` Biblical Hebrew, `he` Hebrew, `arc` Aramaic, `grc` Ancient Greek, `la` Latin, `en` English, `zxx` none |
| `coverage` | `summary` in words, and counts such as `books`, `verses`, `articles` or `models` where they are known |
| `licenses` | Every license that applies: `Public-Domain`, `CC0-1.0`, `CC-BY-4.0`, `CC-BY-SA-4.0` |
| `published_license` | The license label exactly as the release's manifest gives it |
| `license_note` | Present where `licenses` and `published_license` need explaining |
| `license_status` | `unclear` where the license of a source is in doubt. `license_note` then says what is affected |
| `attribution` | A short credit. The full one is in the release's `ATTRIBUTION.md` |
| `links` | How links were made; see below |
| `sources` | What the data was made from; see below |
| `notes` | Anything else a user should know |
| `files`, `total_size` | Files with `name`, `title`, `url`, `size` in bytes, `sha256` and `licenses` |
| `notices` | `ATTRIBUTION.md` and `LICENSES.txt` of the release. Pass them on with the data |

A file may also have `unpacked_size` and `unpacked_sha256` for the contents of an `.xz` file; `books`, `verses`, `sources` and `links` for that file alone; and, for models, `group`, `attribution`, `source_urls` and `original`.

### Links

`links.made_by` lists every way the dataset's links were made:

| Value | Meaning |
|---|---|
| `published` | Taken over from the named source, which made them |
| `automatic` | Made by a program that follows rules or a trained aligner |
| `ai` | Made or chosen by an AI language model |
| `human` | Made by a person for this project |
| `unstated` | The release does not say |

An empty list means there are no links. `counts` gives the number made each way where the files record it. `reviewed` is `true` or `false` if the release says whether a person checked the links, and `null` if it does not say. `note` explains the rest.

### Sources

Each source has `id`, `title`, `by`, `license`, `url`, `version` and `credit`. `version` pins what was used: a commit, version, date or checksum. `published_license` is the source's label as the pack gives it, `changes` says what was changed, `role` says what the source was used for, and `pins` lists the exact files used with their addresses and checksums.

### Excluded releases

`excluded` lists published releases that the catalog does not offer, with the reason. They stay online for older apps. No channel may point at one. One whose label was corrected also has `licenses`, `published_license`, `license_note`, `attribution` and `sources`, as a dataset has.

## How it is built

`catalog.json` is generated; do not edit it.

| File | Holds | Comes from |
|---|---|---|
| `catalog/releases.json` | Every published file with its size and SHA-256, and each release's title and description | GitHub, by `build_catalog.py fetch` |
| `catalog/releases/<tag>/` | Each release's manifests, credits and licenses | The same |
| `catalog/facts.json` | Link counts, sources and coverage recorded in the packs | The packs, by `build_catalog.py facts` |
| `catalog/licenses.json` | The license each source states, with the page it was read on and the date | Written by hand |
| `catalog/datasets.json` | Titles, editions, descriptions and other sources | Written by hand |
| `catalog/catalog.json` | All of it together | `build_catalog.py build` |

`fetch` refuses to go on if a published file has changed or disappeared. To repeat `facts`, download the releases into one folder each and check that nothing changes:

```sh
gh release download rashi-v1 --repo mmccray/open-antiquity --dir packs/rashi-v1   # and so on for each release but models
python3 tools/build_catalog.py facts --packs packs --check
python3 tools/build_catalog.py build --check
```

## Validator

```sh
python3 tools/validate_catalog.py --strict
python3 -m unittest discover -s tests
```

The validator uses no network and gives the same answer every time. `--packs FOLDER` also checks downloaded files. CI runs both commands.

| Code | Problem |
|---|---|
| `license-unknown` | No license, or one the catalog does not know |
| `license-restricted` | A license with limits, such as NonCommercial, NoDerivatives or ODbL |
| `license-share-alike` | Made with a share-alike source, but not share-alike itself. Links and word positions taken from a share-alike text count |
| `license-unrecorded` | A release, file or source without an entry in `licenses.json` |
| `license-mismatch` | A manifest, dataset or channel gives another license than the record |
| `license-uncorrected` | A published label is wrong, and the release description or the catalog does not correct it |
| `license-unclear` | A source whose license is in doubt, in a new release, or in an old one that does not say so in the catalog, the channel and REVIEW.md |
| `credit-missing` | No attribution, source, maker, `ATTRIBUTION.md` or `LICENSES.txt` |
| `source-unpinned` | A source without a version |
| `link-method-missing` | It is not said how the links were made |
| `checksum-mismatch`, `size-mismatch` | A file, manifest or channel differs from what was published |
| `file-too-large` | A file of 50 MB (50,000,000 bytes) or more |
| `file-unpublished` | A file that is not part of the release named |
| `channel-broken` | A channel that does not lead to a release the catalog offers |
| `private-path` | A kind of file this repository does not hold, such as application code or a database |
| `private-content` | Application code, a key, a token, a personal e-mail address, a private repository or a path on someone's computer |
| `job-file` | A working note. A warning, but an error with `--strict` |
| `release-missing`, `release-unknown` | A published release or file nobody described, or a described one nobody published |
| `readme-release-missing` | README.md does not link to a release |
| `catalog-stale` | `catalog.json` must be built again |
| `duplicate-id`, `missing-field`, `missing-file`, `bad-json` | The catalog's own files are wrong |

### The license record

The validator compares every label with `catalog/licenses.json`: `sources` by id, `works` by the address of the 3D model that ours was made from, `originals` by maker, and `releases` by file. `credit` lists words that both the catalog and the release must give.

A published file is never changed, so a wrong label inside one stays. The record then has `embedded_label` with the wrong label, `embedded_in` with the places, and `correction` with what the release description must say.

Two lists in `tools/check_licenses.py` let existing releases through: `LEGACY_RESTRICTED` for `atlas-levant-v1` (ODbL 1.0 and Copernicus DEM), and `LEGACY_UNCLEAR` for `linked-v1` and `linked-v2` (see REVIEW.md, item 1). Each names one published file by its checksum. Nothing new may be added to them.

The two `private-` checks look for known kinds of file and text. They cannot recognize every private thing, so a person must still read what is added. `tools/hexapla/` is allowed because it holds a compiler and its small tables, not compiled data, and `tools/english/` for the same reason. If a new kind of file belongs here, add it to `ALLOWED_PATHS` in `tools/validate_catalog.py` and say why.
