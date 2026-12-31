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

No channel points at `new-testament-v1`, `models-v2`, `bsb-v1` or `kjv-v1`. For all but the first this is on purpose. `linked-v1` has been replaced by `linked-v2`.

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

## 10. Berean Standard Bible

- **License.** Confirmed on December 31, 2026 from the publisher's own [terms](https://berean.bible/terms.htm) and [licensing](https://berean.bible/licensing.htm) pages: public domain since April 30, 2023, the translation tables included. The quotations and checksums are in `tools/english/sources.json`. The publisher asks that works which vary from the official text not use the Berean name; the words here do not vary.
- **Two files of the publisher differ.** In 1,395 verses the USFM and `bsb.txt` have the same words but other signs or blanks. Most are blanks beside dashes; some are slips of the conversion, such as `goodbye .`. The verses here are those of `bsb.txt`, and the USFM is kept whole beside them. In Deuteronomy 32:43 and 1 Chronicles 1:17 the USFM has brackets that `bsb.txt` lacks.
- **Sixteen verses are empty** in `bsb.txt`, such as Matthew 17:21. The BSB gives their words in footnotes only. They are kept as empty verses.
- **The tables' slips are kept.** 11 cells hold bits of HTML or a lone bracket. The tables have no cell for "of silver" in Exodus 38:28 and "Then she tightened it" in Judges 16:14.
- **627 of 443,626 source words have no link**, because the edition behind the tables has a word that Miqra's text lacks, or the reverse (255 words). 593 of them are in the New Testament, where the tables follow other editions than the SBLGNT in places.
- **No person has checked the links.** A program made them by the letters and the order of the words.

## 11. King James Version

- **United Kingdom.** The King James Version is in the public domain in most of the world. In the United Kingdom the Crown holds perpetual rights in it under letters patent, and printing it there, or importing printed copies, needs permission. eBible.org says so on its license page, and the pack says so in `ATTRIBUTION.md`, `LICENSES.txt` and its table `meta`. Nobody has given an opinion on whether a digital copy offered to readers there is affected. **To settle:** ask someone who knows that law before an app offers the pack in the United Kingdom.
- **License of the electronic edition.** eBible.org marks `eng-kjv2006` as public domain without conditions (read on December 31, 2026).
- **Strong's numbers left out.** The edition ties them to words. They are not part of the translation, and their terms are not stated apart from the text's.
- **Some notes look later than 1611 or 1769.** Most are the translators' own from the margin. A few explain things in a modern way, such as `leviathan: probably an extinct animal of some kind` (Job 41:1), the note on behemoth (Job 40:15), and `selvedge: an edge of cloth so woven that it cannot unravel` (Exodus 26:4, 36:11). The source calls the whole edition public domain and does not say who wrote them. They stay as they are. **To settle:** compare the notes with a scan of an old printing.
- **59 verses were placed by an AI.** Claude read them beside the Hebrew and Greek, because the King James Version divides them in another place than the BSB. They are in `tools/english/kjv-verses.tsv`. No person has checked them.

## 12. English verse numbers

- **Verses that cannot be parted.** In 4 verses of the BSB (Matthew 25:16, Romans 3:25, Ephesians 2:15, Hebrews 3:9) and 6 of the King James Version (Mark 7:21, Acts 3:1 and 24:18, Ephesians 2:15, 1 Thessalonians 1:3 and 2:11) the words of two Greek verses are mixed. Both verses are named, without a place.
- **21 verses in each are placed by number alone**, because one side has no words there to compare: Joshua 21:36-37, 16 verses of the Received Text such as Matthew 17:21, and Romans 16:25-27.
- **Nehemiah 7:68** is not in the Hebrew text that Miqra shows. It is kept and marked `absent`.
