# Philo of Alexandria

`tools/import_philo.py` turns the Greek works of Philo in [First1KGreek](https://github.com/OpenGreekAndLatin/First1KGreek) (`data/tlg0018`, the edition of Cohn, Wendland and Reiter) into a data pack. Miqra's pack `philo-v1` is made from it. This page says how to build it and what is in it.

```sh
python3 tools/import_philo.py fetch  --source ../philo-source
python3 tools/import_philo.py build  --source ../philo-source --out ../philo-packs
python3 tools/import_philo.py verify --source ../philo-source --out ../philo-packs
```

It needs Python 3.9 or later. Only `fetch` uses the network. [`sources/philo.json`](../sources/philo.json) pins the commit and the SHA-256 of every source file; `build` stops if one differs. The same source always gives the same bytes. Keep both folders outside this repository.

## License

Each work is taken only if every license in its own TEI header is CC BY-SA 4.0. Any other is left out and listed in `report.json`. At the pinned commit all 31 works pass. Both packs are CC BY-SA 4.0 as a whole, so keep them apart from data under other licenses. `ATTRIBUTION.md` names everyone the source files credit and repeats their notes on corrections.

## The pack: `philo/`

Every `.jsonl` file holds one JSON object on each line, in reading order.

| File | Holds |
|---|---|
| `works.jsonl` | Titles, headings, people, printed edition, corrections, source file and counts of each work |
| `sections.jsonl` | The text |
| `notes.jsonl` | Marginal notes and the apparatus |
| `citations-source.jsonl` | Scripture citations that the edition prints |
| `citations-inferred.jsonl` | Likely quotations found by a program |
| `report.json` | What was left out, not read or withheld |

### Text

`id` is the CTS address, such as `urn:cts:greekLit:tlg0018.tlg002.1st1K-grc1:3.108`. `book` is `null` in a work without books.

- `text` is the running text as the source has it, misreadings included. Line ends are spaces; paragraphs, headings and lines of verse are parted by `\n`. A word hyphenated at a line end is joined and the place marked. Unicode is NFC.
- Offsets (`at`, `start`, `end`) count code points of `text`.
- `marks` holds page (`pb`, volume and page of the printed edition) and line numbers (`lb`), and older chapter and page numbers (`milestone`).
- `editorial` says what the editors did: `add` is a word they supplied, `bracketed` one they rejected (the brackets are in the text), `gap` a lacuna (`* * *`), `sic` a reading replaced by the one before it and kept only here, `corr` its correction. `head` and `verse-line` mark headings and verse.
- `notes` lists the notes of the section. A note's `at` is where its mark stands.

### Citations the edition prints

`where` is `text` for citations in brackets, such as `(Gen. 1,27)`, and `apparatus` for the editors' list under the page, such as `17 Deut. 13,12 sqq.` These are the editors' words, not Philo's. `raw` is the source's wording; `book` and `verses` are the reading of it, in the edition's own verse numbers, which are those of Swete's Septuagint. `ibid` marks a citation read with the one before it.

A citation in the apparatus names a printed line. `philo_id` is set only where that line stands in one section for certain; otherwise it is `null` and `candidates` lists the possible sections.

If a range runs into another chapter, `verses` gives its first verse. Citations inside editors' remarks, such as references to Origen's homilies, are not taken.

### Inferred quotations

Method `same-words-v1`: at least six words in a row are the same as in Swete's Septuagint (`data/tlg0527` of the same commit, CC BY-SA 4.0), apart from accents, breathings, capitals and punctuation. No match is certain, and every row says so. No person has reviewed them.

| `confidence` | When |
|---|---|
| `high` | The words stand in one place only, and the edition cites that verse in the same section, or the run has 9 words or more in quotation marks, or 12 without |
| `medium` | One place only, and either quotation marks or 9 words |
| `low` | The words stand in several places (`also_in`) |

## The Miqra exchange pack: `philo-miqra-exchange/`

A separate, removable folder for the Miqra reader: `manifest.json` (`schema_version` 1), `philo.jsonl` with `id`, `work`, `title`, `book`, `section` and `text`, and two lists of links with `philo_id`, `book`, `chapter`, `verse` and `kind`: `citations-source.jsonl` and `citations-inferred.jsonl`. The editors' additions stand in `⟨ ⟩`, as in print.

Links use the Hebrew verse numbers of Miqra according to the Masorah, so `Psalm. 22,1` becomes `PSA` 23:1. `verse_numbers_version` 2 in the manifest says that every chapter has been given them; a pack without it still has Swete's in Exodus 21:16-17, 25:6-34 and Deuteronomy 14:14-28. A link is withheld if its verse is not sure:

- the citation names a whole chapter, or a verse that does not exist or cannot be read;
- the Greek and Hebrew are arranged differently (Exodus 28:23-43 and 36:9-40:38, Jeremiah from chapter 25);
- the section of an apparatus citation is not certain;
- an inferred match is not `high`.

An open range links to the verses it names, and `s.` also to the next one; `ss.` and `sqq.` give no end, so nothing is added. Inferred links leave out verses that the edition cites in the same section. The main pack keeps everything.

## Checks

`verify` reads the XML a second time without the compiler's code and compares every letter outside the notes, the number of sections and notes, and the checksums. `tests/test_philo.py` uses short made-up TEI files and no network.
