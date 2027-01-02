# Open Antiquity

Open data for studying the ancient world and its languages. The collection is not tied to any one language or application. It currently includes:

- **Ancient texts:** the New Testament in Greek and Hebrew, Field's Hexapla, and the Greek works of Philo of Alexandria.
- **Word studies:** links between words, dictionary senses, ancient versions, referents, related passages and parallel passages, across the Hebrew Bible and the New Testament.
- **Commentary and reference:** Rashi's commentary, notes on difficult readings, and a field guide to animals, plants and objects.
- **English Bibles:** the Berean Standard Bible and the King James Version, mapped to Hebrew and Greek verse numbers.
- **Maps:** relief map tiles of the Levant.
- **3D models:** animals, plants, people, buildings and everyday objects of the ancient Near East, each tied to a Hebrew word.

## License policy

Each dataset and source keeps its own license. New contributions must be in the **public domain** or under **CC0**, **CC BY** or **CC BY-SA**, with credits for every source. The one exception is the superseded first atlas, [atlas-levant-v1](https://github.com/mmccray/open-antiquity/releases/tag/atlas-levant-v1), whose map data is under **ODbL 1.0** (with Copernicus DEM data under its own license); new contributions under ODbL are not accepted. See [Licenses](#licenses) and [CONTRIBUTING.md](CONTRIBUTING.md).

> **Note:** The Septuagint layer from lxx-morph is retained in linked-v1 (Jonah) and linked-v2 (Minor Prophets). Its upstream license is still unclear; see [lxx-morph issue 1](https://github.com/OpenScriptorium/lxx-morph/issues/1) and [REVIEW.md](REVIEW.md), item 1.

## Contributing

Corrections, new open datasets, reviews of links between texts and words, 3D models and tooling are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md), open an [issue](https://github.com/mmccray/open-antiquity/issues) or a pull request, or ask a question in [Discussions](https://github.com/mmccray/open-antiquity/discussions). For a place to start, see the [good first issues](https://github.com/mmccray/open-antiquity/labels/good%20first%20issue) and [REVIEW.md](REVIEW.md).

## Download

All datasets are published on the [Releases](https://github.com/mmccray/open-antiquity/releases) page. GitHub's "Latest" release is only one dataset, not the whole collection; use the catalog to find the one you need.

### Find a dataset

[`catalog/catalog.json`](catalog/catalog.json) lists every published dataset with its edition, languages, coverage, sources, version, license, credits, checksums and sizes, and says whether its links were made automatically or by AI. A small tool reads it. It needs Python 3.9 or later and nothing else:

```sh
python3 tools/open_antiquity.py list
python3 tools/open_antiquity.py show rashi-v1
python3 tools/open_antiquity.py download rashi-v1 --unpack
python3 tools/open_antiquity.py download models-v2 --file lion.usdz
```

`download` checks the size and SHA-256 of every file and also saves its credits and licenses. [docs/CATALOG.md](docs/CATALOG.md) describes the format, and [CONTRIBUTING.md](CONTRIBUTING.md) says how to add a dataset.

### Texts, word studies, commentary and English Bibles

- [new-testament-v1](https://github.com/mmccray/open-antiquity/releases/tag/new-testament-v1): the New Testament in Greek (SBLGNT, CC BY 4.0) and in Hebrew (Salkinson-Ginsburg, public domain, with word tags under CC BY 4.0), with word analysis; it has no channel.
- [related-passages-v1](https://github.com/mmccray/open-antiquity/releases/tag/related-passages-v1): links between related and parallel Bible passages (CC BY-SA 4.0); current release: `channels/related.json`.
- [who-is-he-v1](https://github.com/mmccray/open-antiquity/releases/tag/who-is-he-v1): links from verbs and pronouns to what they refer to (CC BY-SA 4.0; word positions from Miqra according to the Masorah, Hebrew Wikisource); current release: `channels/referents.json`.
- [rashi-v1](https://github.com/mmccray/open-antiquity/releases/tag/rashi-v1): Rashi's commentary on the Hebrew Bible (public domain and CC0 1.0) and links to the words it discusses (CC BY-SA 4.0); current release: channels/rashi.json.
- [field-guide-v1](https://github.com/mmccray/open-antiquity/releases/tag/field-guide-v1): articles on animals, plants and objects in the Bible (CC BY-SA 4.0); current release: channels/field-guide.json.
- [textual-notes-v1](https://github.com/mmccray/open-antiquity/releases/tag/textual-notes-v1): alternative readings and confidence ratings for difficult passages in the Hebrew Bible (CC BY-SA 4.0); current release: channels/textual-notes.json.
- [linked-v1](https://github.com/mmccray/open-antiquity/releases/tag/linked-v1): linked word studies, starting with Jonah (labelled CC BY-SA 4.0; the license of its Septuagint layer is unclear, see [REVIEW.md](REVIEW.md), item 1); superseded by linked-v2.
- [linked-v2](https://github.com/mmccray/open-antiquity/releases/tag/linked-v2): linked word studies for all 39 books of the Hebrew Bible (labelled CC BY-SA 4.0; the license of its Septuagint layer is unclear, see [REVIEW.md](REVIEW.md), item 1); current release: channels/linked.json.
- [linked-greek-v1](https://github.com/mmccray/open-antiquity/releases/tag/linked-greek-v1): linked word studies for all 27 books of the Greek New Testament (CC BY-SA 4.0); current release: channels/linked-greek.json.
- [parallels-v1](https://github.com/mmccray/open-antiquity/releases/tag/parallels-v1): passages that stand twice in the Hebrew Bible, joined word by word, with their differences (CC BY-SA 4.0); current release: channels/parallels.json.
- [hexapla-v1](https://github.com/mmccray/open-antiquity/releases/tag/hexapla-v1): Field's Hexapla, what survives of the Greek translations of Aquila, Symmachus, Theodotion and others, from Frederick Field's edition of 1875 (CC BY 4.0); superseded by hexapla-v2. [docs/HEXAPLA.md](docs/HEXAPLA.md) describes the data and how to build it.
- [hexapla-v2](https://github.com/mmccray/open-antiquity/releases/tag/hexapla-v2): Field's Hexapla, correcting footnotes cut short at page breaks and Numbers 25:4 (CC BY 4.0); current release: channels/hexapla.json.
- [philo-v1](https://github.com/mmccray/open-antiquity/releases/tag/philo-v1): Philo of Alexandria's 31 Greek works from First1KGreek (CC BY-SA 4.0), with the Bible verses they cite; current release: channels/philo.json. [docs/PHILO.md](docs/PHILO.md) says how the text is imported.
- [hebrew-dictionary-v1](https://github.com/mmccray/open-antiquity/releases/tag/hebrew-dictionary-v1): a Hebrew dictionary of the Hebrew Bible in Hebrew, in the words of Metzudat Zion (public domain), with simplified definitions written by AI (CC BY 4.0) and the usual words of the Targums and the Vulgate (public domain; Targum Onkelos CC BY-SA 4.0); it has no channel. [docs/HEBREW-DICTIONARY.md](docs/HEBREW-DICTIONARY.md) describes it.
- [hebrew-dictionary-septuagint-v1](https://github.com/mmccray/open-antiquity/releases/tag/hebrew-dictionary-septuagint-v1): the usual Greek words of the Septuagint for entries of the Hebrew dictionary (`lxx-morph`, maker's label CC BY 4.0; upstream license unclear, see [REVIEW.md](REVIEW.md)); it has no channel.
- [bsb-v1](https://github.com/mmccray/open-antiquity/releases/tag/bsb-v1): the Berean Standard Bible, with the Hebrew, Aramaic or Greek word behind each piece of the English (public domain), and with every verse and word placed in Hebrew and Greek verse numbers (CC BY-SA 4.0); it has no channel. [docs/ENGLISH.md](docs/ENGLISH.md) describes the data and how to build it.
- [kjv-v1](https://github.com/mmccray/open-antiquity/releases/tag/kjv-v1): the King James Version in the standardized text of 1769 (public domain; in the United Kingdom, printing it needs permission from the Crown), with every verse placed in Hebrew and Greek verse numbers (CC BY-SA 4.0); it has no channel. [docs/ENGLISH.md](docs/ENGLISH.md) describes it too.
- [peshitta-v1](https://github.com/mmccray/open-antiquity/releases/tag/peshitta-v1): the Syriac New Testament (Peshitta, BFBS 1905–1920, pulled from CrossWire under CrossWire's Public Domain label), with Hebrew-script transliteration, Mosul 1891 vowels (CC0 1.0, off by default), and automatic lemma glosses (CC BY 4.0); current release: channels/peshitta.json.

### Maps

- [atlas-levant-v2](https://github.com/mmccray/open-antiquity/releases/tag/atlas-levant-v2): unlabeled relief map tiles of the Levant (CC BY 4.0), made only from public-domain data: NASA/USGS SRTM elevation and Natural Earth coasts, lakes and rivers; current release: channels/atlas.json. `build.json` in `levant.zip` lists every source file with its address and SHA-256.
- [maps-gazetteer-v1](https://github.com/mmccray/open-antiquity/releases/tag/maps-gazetteer-v1): the places of the Bible, their names in English, Hebrew, Aramaic and Greek, and the verses and words that name them (CC BY 4.0). The two packs made from Miqra according to the Masorah are separate and CC BY-SA 4.0. Points come from OpenBible.info, Wikidata, Natural Earth and NASA SRTM; current release: channels/maps.json.
- [atlas-levant-v1](https://github.com/mmccray/open-antiquity/releases/tag/atlas-levant-v1): superseded. Its tiles are distributed under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/), © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Its rivers are OpenStreetMap geometry, most of it by way of OpenBible.info, and its heights and water are from Copernicus DEM GLO-30, under its own license. The files inside the release still say CC BY 4.0; that label is wrong. See that release's ATTRIBUTION.md and LICENSES.txt.

### 3D models

The first release, [models-v1](https://github.com/mmccray/open-antiquity/releases/tag/models-v1), contains 55 models in USDZ format, grouped into Animals, Body Parts, Landscapes, and Objects. The model files are stored as release assets, not in git.

[models-v2](https://github.com/mmccray/open-antiquity/releases/tag/models-v2) contains 281 3D models in USDZ format, licensed CC BY 4.0 or CC0 1.0. The models channel remains on the first release for compatibility with older apps.

[models-v3](https://github.com/mmccray/open-antiquity/releases/tag/models-v3) contains the 270 models that a person has approved, in USDZ format, licensed CC BY 4.0 or CC0 1.0. Use this one.

Open the release and download individual files under Assets, or download a model with curl:

```sh
BASE=https://github.com/mmccray/open-antiquity/releases/download/models-v1
curl -fLO "$BASE/manifest.json"
curl -fLO "$BASE/lion.usdz"
```

To download every model in the release:

```sh
gh release download models-v1 --repo mmccray/open-antiquity --pattern '*.usdz'
```

Check each downloaded model against the SHA-256 value in the manifest.

## Manifest

`manifest.tsv` is a UTF-8, tab-separated file with a header row and one row per model. `manifest.json` contains the same records in a `models` array, along with a `version` and a `packs` list giving each pack's `id`, `title`, `count`, and total `size` in bytes.

| Column | Meaning |
|---|---|
| `slug` | Unique identifier for the model |
| `pack` | Pack the model belongs to |
| `strongs` | Dictionary concordance number for the associated word (currently Hebrew Strong's numbers) |
| `lemmas` | Dictionary form of the associated word |
| `file` | Model filename |
| `title` | Display name |
| `url` | Download location: a relative filename appended to the release download URL, or a full HTTP(S) URL |
| `sha256` | Lowercase SHA-256 checksum of the file |
| `size` | File size in bytes |
| `author` | Creator or creators |
| `license` | License for that model |
| `source_url` | Original source link or links, separated by spaces; empty for an original contribution, whose maker is in `author` |

For `models-v1`, the download URL of a relative entry is:

```text
https://github.com/mmccray/open-antiquity/releases/download/models-v1/<url>
```

## Models channel

[`channels/models.json`](channels/models.json) always names the current models release. Apps read it from one stable address, so they need no release number of their own:

```text
https://raw.githubusercontent.com/mmccray/open-antiquity/main/channels/models.json
```

| Field | Meaning |
|---|---|
| `schema` | Version of this file's format and of the manifest's columns, currently `1`. Readers ignore a schema they do not know. |
| `channel` | Always `models` in this file |
| `release` | Whole number that goes up by at least one with every release. Readers ignore a number lower than the one they have. |
| `base_url` | Download address of the release, without a final slash. Relative `url` values in the manifest are appended to it. |
| `manifest` | Name of the manifest file in that release |
| `manifest_size` | Size of the manifest in bytes |
| `manifest_sha256` | Lowercase SHA-256 checksum of the manifest |
| `licenses` | Every license in the release, by the catalog's names. Where the manifest says something else, this is right |
| `license_status` | `unclear` where the license of a source is in doubt; otherwise left out |
| `license_note` | Explains the two fields above where needed |

New fields may be added without a new `schema`; readers ignore fields they do not know.

### Publishing a new models release

1. Upload every model, `manifest.tsv`, `manifest.json`, `ATTRIBUTION.md`, and `LICENSES.txt` to a **new** tag such as `models-v2`. Each release is complete: include the unchanged models too. Never change, rename, or delete the assets of a published release, because older readers still download from it.
2. Keep each model's `slug` from release to release, and never give one model's `file` name to another. Models may be added, changed, or left out, and a new `pack` id is allowed.
3. Download the published `manifest.tsv` and take its size and checksum:

   ```sh
   curl -fLO https://github.com/mmccray/open-antiquity/releases/download/models-v2/manifest.tsv
   wc -c manifest.tsv
   shasum -a 256 manifest.tsv
   ```

4. Only when all assets are up, edit `channels/models.json`: raise `release`, and set `base_url`, `manifest_size`, and `manifest_sha256`. Update the root `manifest.tsv` and `manifest.json` in the same commit and push to `main`. The new address can take a few minutes to appear everywhere.

5. Add the release to the catalog, as [CONTRIBUTING.md](CONTRIBUTING.md) describes.

To go back to an earlier release, point `base_url` and the manifest fields at it and still raise `release`.

## Licenses

There is no single license for everything in this repository. Each asset keeps its own license: public domain, CC0 1.0, CC BY 4.0 or CC BY-SA 4.0, apart from the legacy atlas-levant-v1 (ODbL 1.0 and Copernicus DEM). The license of the Septuagint layer in linked-v1 and linked-v2 remains unclear, as noted above. Adapted assets retain the license of their source material. Our original contributions, including this README and the manifests, are available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The first release uses CC BY 4.0 and CC0 1.0. See [ATTRIBUTION.md](ATTRIBUTION.md) for credits, source links, and a description of changes, and [LICENSES.txt](LICENSES.txt) for the per-model license list.

Every other release carries its own `ATTRIBUTION.md` and `LICENSES.txt`; include them when you pass the data on.
