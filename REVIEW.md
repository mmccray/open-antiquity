# Points for review

Open questions about published data. Nothing was hidden, relabeled or removed because of them.

## 1. License of the Septuagint text in the linked word studies

**Datasets:** `linked-hebrew-v1`, `linked-hebrew-v2` (Jonah and the other books of the Twelve).

The packs take their Greek text and its links to the Hebrew from [lxx-morph](https://github.com/OpenScriptorium/lxx-morph) at commit `c91f6b1`, which is under CC BY 4.0. Its README says the Greek is derived from a public-domain digital edition by Eliran Wong. The repository [LXX-Rahlfs-1935](https://github.com/eliranwong/LXX-Rahlfs-1935) states CC BY-NC-SA 4.0 instead, and says its text comes from CCAT data that asks each user for a declaration. (Read on 30 December 2026.)

New publication of the lxx-morph layer is on hold until its license is clarified. It is not known whether lxx-morph used that repository or another edition. The 1935 text itself is a separate question from the digital edition. The catalog gives the license the packs give and carries a note. **To settle:** ask lxx-morph which files were used and under what terms. If they were the NonCommercial ones, the Greek layer needs another source in a new release.

## 2. who-is-he-v1 license — corrected

Resolved on December 30, 2026. The release description and this catalog now label the pack CC BY-SA 4.0 and credit Miqra according to the Masorah (Hebrew Wikisource), whose word positions appear in the table reader. Individual sources keep their original licenses. The original release assets and manifests remain unchanged for compatibility with existing apps.

## 3. Which Hebrew text `nt-salkinson-v1` was checked against

`ATTRIBUTION.md` says only those dictionary numbers "the Hebrew Bible bears out" were kept, and that glosses were found by the pointed form in the Hebrew Bible. It does not say which edition. If it was Miqra according to the Masorah, point 2 applies here too.

## 4. Sources that cannot be pinned from the published files

- The Sefaria and Vulgate texts in `linked-hebrew-v1` and `linked-hebrew-v2` are pinned by "sha256 in raw/SHA256SUMS", but that file is not published.
- The dataset's own links have the version `pilot`.
- `models-v1`, `models-v2` and `models-v3` do not give the versions or download dates of the Sketchfab and MakeHuman originals.
- `textual-notes-v1` does not give the revision of Miqra according to the Masorah that its verse numbers follow.

## 5. How models were tied to Hebrew words

The model releases do not say who or what chose the Strong's number of each model, so the catalog says `unstated`.

## 6. `atlas-levant-v1`

The release description was corrected on December 30, 2026 to ODbL 1.0 with OpenStreetMap attribution. Excluded from the catalog: its tiles contain OpenStreetMap data (ODbL 1.0) and Copernicus DEM data, though its manifest says CC BY 4.0. The atlas channel already points at `atlas-levant-v2`. The old release stays online for older apps.

## 7. Releases without a channel

No channel points at `new-testament-v1` or `models-v2`. For `models-v2` this is on purpose. `linked-v1` has been replaced by `linked-v2`.

## 8. Field's Hexapla

- **Greek put back by Field.** Field prints in smaller type the Greek that he made himself from Syriac or Latin witnesses. The transcription does not record the type size, so the data cannot say which readings these are. The footnotes name the witness (often "Syro-hex."). **To settle:** ask the transcription's editor to mark the small type, or mark it from the scans.
- **Numbering described differently.** The source's README says its verse numbers follow the Westminster Leningrad Codex. In Exodus 20 and Deuteronomy 5 they follow the numbering with 23 and 30 verses, which is also Miqra's. The numbers are used as they are.
- **Little of it is checked.** 53 of 66,241 readings were compared with the scans. The transcription and the English notes were made with Claude and, by the editor's own account, not proofread completely.
- **One reading set apart.** Psalm 43:5, Quinta, ταπεινοῦσαι: a blot covers the end of the word in the scan. **To settle:** look at another copy.
- **Readings the transcriber doubted.** 49 more hold `[?]`, mostly signs and Syriac words. They stay as they are.
- **Entries placed by hand.** 69 entries where the printed number, the Hebrew words and the neighbours disagree are listed with reasons in `tools/hexapla/placements.json`.

## 9. Philo pack

Points about the source at commit `7d1ceb0`. The text was left as it is.

- **Broken readings.** A few words are garbled in the source, mostly where a bracketed word was typed over itself: `tlg001` 24, `tlg009` 133 (`διττὰιὰ στόματος`), `tlg014` 196, `tlg019` 1.15, `tlg024` 1.330 and 2.235, `tlg030` 74. `tlg025` 14 has a stray backslash. `tlg023` 123 and 145 have a closing bracket without an opening one in the same section.
- **Headings and apparatus** were corrected less than the text. Some headings mix Latin and Greek letters, one contains `x003E;`, and the apparatus has many misreadings, such as `Lev. 236` for 23,6. A misread number that still names a real verse cannot be noticed.
- **Misprinted or misread citations:** `Deut. 33,39` (`tlg006` 167), `Gen. 38, 31` (`tlg019` 1.221), `Gen. 50. 19` (`tlg021`), `Gen. 21,ὁ` (`tlg018` 137) and `(10, 23)` without a book (`tlg019` 1.117). They have no link.
- **`ibid.`** is read with the citation before it. That is a rule, not something the source states.
- **Verse numbers.** The table from the edition's numbers to the Hebrew ones was written for this import. A program compared the 1,768 verses that the pack names, by their words, with the Greek that stands beside the same Hebrew verse in Miqra: 1,720 agree, and the other 48 are missing numbers, passages in another order, misprints or loosely divided verses. That comparison put right Exodus 21:16-17, 25:6-34 and Deuteronomy 14:14-28. No person has checked the table.
- **Vertical bars** (`|`) stand in 37 sections. The source does not explain them.

## 10. Faults that the data integrity gate found in two releases

Both are corrected in the compilers. The releases stay as they were published, and `integrity/check.py` prints their faults until the corrections are out.

- **`hexapla-v1`.** 491 English footnotes and 14 Latin ones stop where their page ends, and Numbers 25:4 lacks the words after a page break. The rest is in the source. The compiler now reads on over the page, with tests. The next release, `hexapla-v2`, waits for the maintainer.
- **`linked-v2`.** In eight books of the Twelve the Vulgate has a space before a closing mark ("suum !"). The mark was given to the next word, so that 97 links led to the wrong Latin word in an app, and ten verses lost their last mark. The app's compiler is corrected. The corrected packs still hold the Septuagint text of point 1, so they are not published while that is on hold.

## 11. What the gate cannot prove here

Only Philo and the Hexapla are compiled in this repository, and `integrity/derive.py` derives their expectations from the pinned sources. The expectations of the other packs were derived in the app's private repository from the public sources that each release names. No open program here repeats that yet.
