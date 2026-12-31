# Field's Hexapla

Origen's Hexapla set the Hebrew Bible beside its Greek translations. It is lost; Frederick Field collected what survives in *Origenis Hexaplorum quae supersunt* (Oxford 1875). `tools/hexapla/` compiles that edition into data: each reading with its translator, verse, footnotes and page.

| Part | License | Used |
|---|---|---|
| Field's edition, 1875 | Public domain | yes |
| [mitkin89/field-hexapla](https://github.com/mitkin89/field-hexapla) 1.1.0, commit `365f2a2d1339eae8e334a4af39328af2812b5fb1`: transcription, data, English footnotes | CC BY 4.0 | yes |
| The same, `assessments/`: modern explanations | CC BY 4.0 | no, they are not Field's |
| The same, `morphology/` | CC BY-SA 4.0 | no; the compiler refuses to open it |

`tests/fixtures/hexapla/source.json` holds short excerpts of the transcription, by Igor Mendel Itkin (ed.), under the same CC BY 4.0 license.

The transcription and the English footnotes were made with Claude and are not fully proofread. **Only readings marked as verified have been compared with the scans** (53 were looked up). Field also prints Greek that he himself put back from Syriac or Latin in smaller type, which the transcription does not record; the footnote names the witness.

## Build

Python 3.9 or later, nothing else. Put the source and the result outside this repository.

```sh
git clone https://github.com/mitkin89/field-hexapla ../field-hexapla
git -C ../field-hexapla checkout 365f2a2d1339eae8e334a4af39328af2812b5fb1
python3 -I tools/hexapla/compile_hexapla.py --source ../field-hexapla --out ../hexapla-out
```

It takes about half a minute and uses no network. A source that differs from the checksums in `sources.json` is refused. Two runs on the same computer give the same files byte for byte. Another version of SQLite may lay out the database differently, with the same contents, and so change its checksum; the JSON lines stay the same.

| Result | Contents |
|---|---|
| `hexapla-v1/` | The release: `hexapla.sqlite.xz`, manifests, credits, licenses, and a channel file to copy when the release is published |
| `field-hexapla/` | The same readings as JSON lines, for Miqra. It stands alone and can be deleted without touching the release |
| `report.json` | Counts, entries without a verse, everything moved, corrected or placed by hand |

## Translators

| Identifier | Printed |
|---|---|
| `aquila`, `symmachus`, `theodotion` | Ἀ. Σ. Θ. |
| `septuagint` | Ο΄. The Greek Bible as Origen edited it, with his signs ※ ÷ ↙ |
| `other-copies`, `lucian` | Alia exempl.; Λ. |
| `quinta`, `sexta`, `septima` | Ε΄. S΄. Ζ΄. (the transcription also writes Ϛ΄.) |
| `the-three`, `the-rest`, `all`, `anonymous` | Οἱ Γ΄. Οἱ λοιποί· Πάντες· Ἄλλος· |
| `hebrew`, `hebrew-text`, `hebr` | Ὁ Ἑβραῖος· Τὸ Ἑβραϊκόν· Ἑβρ. |
| `syrian`, `samaritan`, `josephus`, `origen` | Ὁ Σύρος· Τὸ Σαμαρειτικόν· Ἰώσηπος· Ὠριγένης· |
| `scholion`, `double-reading` | Schol.; Διπλῆ γραφή |
| `uncertain` | A name Field doubts or puts in brackets, such as `(Ἀ.)` or `Σ. (fort. Ἀ.)` |
| `unlabeled` | Words with no name, mostly lists of signs at the end of a chapter |

- `Ἀ. Σ. text` gives one reading for each name, with the same text. The note says so.
- `(Σ. text)` inside another reading becomes a reading of its own.
- `※ Θ. text ↙` inside the Septuagint stays there and is also given for Theodotion. The note says so.
- Collective names are never divided among the three.
- Gaps keep Field's dots, and `Vacat` ("missing") stays as a text. `[?]` is the transcriber's own doubt.

## Verses

Verse numbers are those of the Hebrew Bible as Miqra counts them: Exodus 20 has 23 verses, Deuteronomy 5 has 30. The source gives its lemmas these numbers already. `verses.tsv` holds the length of every chapter.

The compiler repairs three faults in the source's structured files, with the help of its page files:

1. When an entry runs over a page, its second part was tied to the last lemma that already had text. 110 are joined to the right one.
2. 300 entries were left out because their Hebrew words were not found. They are restored.
3. Entries without Hebrew words kept Field's number in chapters that the Hebrew numbers differently. They move with the entries around them.

69 entries were placed by hand, with reasons, in `placements.json`. Another 69 (141 readings) have no verse in the Hebrew Bible, or no certain one, and are kept without one. Most are the Greek additions to Daniel.

## Exchange form

`field-hexapla/manifest.json` has `schema_version` 1, `id`, `title`, `language`, `license`, `attribution`, `source_urls`, `source_commit`, `numbering`, and `files` with `name`, `size`, `sha256` and, for JSON lines, `rows`. [`schema.json`](../tools/hexapla/schema.json) describes the lines and is copied into the folder.

| File | One line is |
|---|---|
| `hexapla.jsonl` | A reading with a verse |
| `unmapped.jsonl` | A reading without one: `chapter` and `verse` are `null` |
| `isolated.jsonl` | A reading looked up on the scan and not settled. Do not show it |
| `entries.jsonl` | What Field prints for one Hebrew phrase: `field_ref`, `hebrew`, `latin` and the whole text, `printed` |

A reading has exactly these fields:

| Field | Meaning |
|---|---|
| `id` | `GEN.1.4.2.2`: book, verse, entry, reading. Without the last number it is the entry's id |
| `book`, `chapter`, `verse` | Three-letter code and Hebrew numbering |
| `translator` | An identifier from the table above |
| `text` | Greek as printed, at times Latin or Syriac. `_…_` marks italics |
| `note` | Footnotes in English, `[11] …`, one to a line. A line `[Dataset note: …]` is ours, not Field's. May be `null` |
| `source_ref` | Volume, page, scan and leaf, and Field's verse number |
| `verified` | `true` only if this reading was compared with the scan |

The release's database also has the Latin footnotes, the printed labels, the names doubted, and the footnotes no reading points to. Its table definitions, with comments, are in `compile_hexapla.py`.

## Checks against the scans

`checks.json` lists each reading looked up: where, why it was chosen, and the result.

| Chosen | Readings | Agree | Corrected | Not settled |
|---|---|---|---|---|
| At random: four for each of the three translators in the Law, Prophets and Writings | 36 | 36 | | |
| Restored entries | 4 | 4 | | |
| Text continued on the next page | 4 | 4 | | |
| The sign of the Sexta | 2 | 2 | | |
| Marked `[?]` by the transcriber | 7 | | 6 | 1 |

`corrections.json` holds the corrections. One changes the translator: at 2 Chronicles 17:6 a hair on the page had turned Ο΄ (Septuagint) into Θ΄ (Theodotion). A check or correction that no longer fits the source stops the build.

## Publishing

1. Build, and upload the files of `hexapla-v1/`, except `channels/`, under the tag `hexapla-v1`.
2. Copy `channels/hexapla.json` into this repository's `channels/`.
3. Add the release to the catalog as [CONTRIBUTING.md](../CONTRIBUTING.md) describes, and move it out of "In preparation" in the README.
