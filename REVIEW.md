# Points for review

Open questions about published data. Nothing was hidden, relabeled or removed because of them.

## 1. Septuagint text in the linked word studies: license still unclear

**Decision, December 31, 2026, 6:13 PM ET:** Mason decided to keep the lxx-morph Septuagint layer. Preserve existing data, private copies and this layer in future versions; do not strip it because of this unresolved license question. Check [lxx-morph issue 1](https://github.com/OpenScriptorium/lxx-morph/issues/1) and the relevant license files monthly, on the 1st of each month. This decision replaces the earlier proposal to remove the layer. New data must still be reviewed before publication.


The license of the Septuagint layer in the public releases `linked-v1` and `linked-v2` is **not settled and has not been cleared**. The CC BY-SA 4.0 label of these releases should not be taken as clearing this layer.

| Where | What |
|---|---|
| `channels/linked.json` | A live channel. It points at `linked-v2` |
| Release `linked-v2` (`linked-hebrew-v2`) | 12 of the 39 files: `linked-hos`, `linked-jol`, `linked-amo`, `linked-oba`, `linked-jon`, `linked-mic`, `linked-nam`, `linked-hab`, `linked-zep`, `linked-hag`, `linked-zec` and `linked-mal` (`.sqlite.xz`). Each holds the Greek verses (table `version`, text `lxx`; 1,050 in all) and their links to the Hebrew words (table `renders`). The other 27 files have no Greek |
| Release `linked-v1` (`linked-hebrew-v1`) | `linked-jon.sqlite.xz`: 48 Greek verses and their links. No channel points at it |
| Release `hebrew-dictionary-septuagint-v1` | `hebrew-dictionary-septuagint.sqlite.xz`: 1,494 Septuagint renderings for the Hebrew dictionary, published under Mason's standing `lxx-morph` exception (Jan 1, 2027). No channel points at it |

**The conflict** (read on December 31, 2026):

- The layer comes from [lxx-morph](https://github.com/OpenScriptorium/lxx-morph), commit `c91f6b1`. Its `LICENSE-DATA` says CC BY 4.0, and its README says the Greek is "derived from the Eliran Wong public-domain digital edition of Rahlfs (1935)". It names no file or commit.
- [LXX-Rahlfs-1935](https://github.com/eliranwong/LXX-Rahlfs-1935), the edition of that name by Eliran Wong, states CC BY-NC-SA 4.0. It says its text is derived from CCAT data and asks each reader to send CCAT's [user declaration](http://ccat.sas.upenn.edu/gopher/text/religion/biblical/lxxmorph/0-user-declaration.txt), which forbids commercial use without consent and asks that access be controlled.
- Someone asked lxx-morph the same question in [its issue 1](https://github.com/OpenScriptorium/lxx-morph/issues/1). It was open and unanswered.
- That the edition of 1935 itself is in the public domain does not settle the terms of the digital text.

Any new release containing this layer must keep an honest note that its license is unclear.

**Earlier proposal, cancelled:** The earlier plan to make a linked release without this layer is cancelled by the December 31 decision above.

## 2. who-is-he-v1 license: corrected

The pack is CC BY-SA 4.0, because its table `reader` holds word positions counted in Miqra according to the Masorah (Hebrew Wikisource, CC BY-SA 4.0). The release description, the catalog and `channels/referents.json` say so. Individual sources keep their original licenses.

**What still says CC BY 4.0 inside the release:** `manifest.tsv`, `manifest.json`, `ATTRIBUTION.md`, `LICENSES.txt`, and the key `license` of the table `meta` in `who-is-he.sqlite.xz`. They are unchanged, because apps check them by checksum. A second release would carry the right label inside.

## 3. Which Hebrew text `nt-salkinson-v1` was checked against

`ATTRIBUTION.md` says only those dictionary numbers "the Hebrew Bible bears out" were kept, and that glosses were found by the pointed form in the Hebrew Bible. It does not say which edition. If it was Miqra according to the Masorah, point 2 applies here too.

## 4. Sources that cannot be pinned from the published files

- The Sefaria and Vulgate texts in `linked-hebrew-v1` and `linked-hebrew-v2` are pinned by "sha256 in raw/SHA256SUMS", but that file is not published.
- The dataset's own links have the version `pilot`.
- `models-v1`, `models-v2` and `models-v3` do not give the versions or download dates of the Sketchfab and MakeHuman originals.
- `textual-notes-v1` does not give the revision of Miqra according to the Masorah that its verse numbers follow.

## 5. How models were tied to Hebrew words

The model releases do not say who or what chose the Strong's number of each model, so the catalog says `unstated`.

## 6. `atlas-levant-v1`: corrected, and a legacy exception

The tiles are under ODbL 1.0, © OpenStreetMap contributors. The atlas channel points at `atlas-levant-v2`, which has none of this data. The first release stays online for older apps, and the catalog does not offer it.

- **What still says CC BY 4.0 inside the release:** `manifest.tsv`, `manifest.json`, `ATTRIBUTION.md`, `LICENSES.txt`, and the `ATTRIBUTION.md` in `levant.zip`.
- **All the rivers are OpenStreetMap's, not only the Yarmuk.** The release credits the Jordan, Jabbok, Arnon, Kishon, Besor, Zered and Brook of Egypt to OpenBible.info under CC BY 4.0. In OpenBible.info's data at commit `7eb18a5`, each of the seven lines that were drawn has the format `osm` and an OpenStreetMap address, and its readme puts such geometry under ODbL 1.0. The catalog lists the addresses.
- **Copernicus DEM** has its own free license, which is none of PD, CC0, CC BY and CC BY-SA. Its notice is given.
- **ODbL section 4.6** asks whoever publishes a work made from a changed database to offer that database or the changes. The catalog names the OpenStreetMap objects and what was done to them. The version of the Yarmuk was not recorded. **To settle:** whether that is enough, or whether to publish the river lines, or to withdraw the release in the public-release cleanup.

The validator lets this one file through by its checksum (`LEGACY_RESTRICTED` in `tools/check_licenses.py`). No new release can use the exception.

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

## 13. Models made by this project

The models credited to ANE Visual Dictionary in `models-v1`, `models-v2` and `models-v3` are CC BY 4.0, as Mason McCray approved. On December 30, 2026 the dictionary's own record had no license for them; it now has one for each. All 55, 281 and 270 rows of the three manifests were compared with that record on December 31, 2026 and agree. Models adapted from Sketchfab works (CC BY 4.0) and from MakeHuman (CC0 1.0) keep their own.

## 14. Sources that may not be published here yet

They are listed so that nobody adds them by mistake. Only the first is in any release.

- **lxx-morph.** Listed separately from the other sources below: Mason decided to retain this layer in linked data; see item 1. Its license remains unclear, and no new data containing it is published without review.
- **Mishnah.** The license depends on the edition. Of the Hebrew ones Sefaria lists, Kehati is under copyright, Torat Emet 357 is CC BY-NC, and Romm, Vilna 1913 is marked public domain. No edition has been chosen.
- **Sifrei Devarim.** Sefaria marks the text taken from Hebrew Wikisource as public domain, though Wikisource gives its texts under CC BY-SA 4.0, and marks Finkelstein's edition (JTS, 1969) as CC BY without showing who granted that.
- **Hebrew Bible recordings of Global Bible Tools.** It states no license for them. Copies of Rabbi Dan Be'eri's readings on archive.org are marked CC BY-SA 3.0; whether they are the same recordings was not checked. The copy of Abraham Shmueloff's readings there has no license.

## 15. Numbers shared with a Septuagint database

In `nt-sblgnt-v1` the ids of Greek words continue the numbering of a Septuagint database made with lxx-morph. The pack holds only the numbers, and dictionary entries from STEPBible for the words that are its own. No Septuagint text, parsing or link is in it.

## 16. Faults that the data integrity gate found in two releases

Both are corrected in the compilers. The releases stay as they were published, and `integrity/check.py` prints their faults until the corrections are out.

- **`hexapla-v1`.** 491 English footnotes and 14 Latin ones stop where their page ends, and Numbers 25:4 lacks the words after a page break. The rest is in the source. The compiler now reads on over the page, with tests. Published as `hexapla-v2` on December 31, 2026; its temporary exception was removed.
- **`linked-v2`.** In eight books of the Twelve the Vulgate has a space before a closing mark ("suum !"). The mark was given to the next word, so that 97 links led to the wrong Latin word in an app, and ten verses lost their last mark. The app's compiler is corrected. The corrected packs still hold the Septuagint text of point 1; the layer stays under the decision in point 1; those corrected packs remain unpublished until they are reviewed with the merged word studies.

## 17. What the gate cannot prove here

Only Philo, the Hexapla, the English Bibles and the Hebrew dictionary are compiled in this repository, and `integrity/derive.py` derives their expectations from the pinned sources. The expectations of the other packs were derived in the app's private repository from the public sources that each release names. No open program here repeats that yet.

## 18. Hebrew dictionary from Metzudat Zion

- **Simplified definitions are AI-written.** All 871 use only words of the Hebrew Bible or of Metzudat Zion himself, which a program checked. DeepSeek (AI) compared every one with his wording: 838 passed, and it called 33 wrong. Claude (AI) read those 33 again and kept them, mostly because the Bible has the very form or pointing that was doubted. No person has checked any.
- **Two meanings were corrected before the first release:** שפט (niphal) at Isaiah 66:16 is entering into judgment, not arguing, and שלו at Ezra 4:22 is negligence, not a mistake.
- **Targum to Chronicles.** It was pulled from Sefaria, which labels this edition Public Domain and names Hebrew Wikisource as its source. Wikisource gives its own texts under CC BY-SA 4.0. The label here is Sefaria's.
- **Septuagint.** The renderings come from lxx-morph (item 1), so they are in `hebrew-dictionary-septuagint-v1`, apart from the rest. The layer is whole. The catalog's checks refuse a new release from an unclear source; a person has to decide on it.
- **Senses and links** were joined by programs and an AI. `basis` and `confidence` say how sure each link is.

## 19. Syriac New Testament (Peshitta)

- **Provenance of the digital text (`peshitta-v1`).** The Syriac text was pulled from CrossWire (`Peshitta` 2.0, courtesy of John Richards) under CrossWire's Public Domain label. The underlying printed edition (British and Foreign Bible Society, 1905–1920) is in the public domain, though Open Library rejects CrossWire's digital text because it lacks digitization provenance demonstrating independence from The Way International (1986) or SEDRA. No claim by either was found. **Decision (Mason, December 31, 2026):** Miqra is not being sold; mark the text as pulled from CrossWire under CrossWire's Public Domain label and record this provenance concern here.
- **No person has checked the lemmas or automatic meanings.** Programs and an AI (Claude) produced them, and every gloss carries `"label": "automatic"`.
- **Vowels are from another edition** (Mosul 1891, via Open Library, CC0 1.0), kept in `vowels` alongside the plain text so readers must leave them off by default and allow users to turn them on.

## 20. Words of `maps-gazetteer-v1` that name one place and are linked to another

**Datasets:** `places-v1`, `places-mam-v1`. The links follow OpenBible.info and STEPBible's TIPNR, which agree on each, and are kept as they give them.

- **2 Samuel 8:12-13 and 2 Chronicles 20:2:** the Hebrew text has ארם (Aram). Both sources read Edom, and the word is linked to `edom`.
- **Joshua 12:23:** the Hebrew text has גלגל (Gilgal). Both sources read Galilee, and the word is linked to `galilee-2`.
- **Psalm 72:10:** Sheba and Seba stand side by side. OpenBible.info has one place there, `sheba-1`, and gives Seba as another of its names, so both words are linked to it.

An app should not show such a Hebrew word as the place's own name. **To settle:** say in a later release, on the link itself, that the reading is not the Hebrew text's.

## 21. Names of peoples and places in `maps-gazetteer-v1`

**Datasets:** `places-v1`, `places-mam-v1`. Every form and link the sources give is kept. The questions are only about which name is marked as preferred. What names a people and what names a place is read from STEPBible's grammar tags.

- **Chaldea, כַּשְׂדִּים:** Hebrew uses the same word for the land and for the Chaldeans ("Ur of the Chaldees", Genesis 11:28). STEPBible tags it as the land 43 times and as the people 35 times. It stays the preferred Hebrew name. The Greek New Testament has only the people, Χαλδαῖος (Acts 7:4), so no name of that edition is preferred.
- **Ethiopia and Nineveh in the Greek New Testament:** only Αἰθίοψ (Acts 8:27) and Νινευίτης (Luke 11:32) are linked, both names of people. Neither is preferred.
- **Libya, Hebrew:** STEPBible tags לוּב as a people. Its other word for the place, כּוּב (Ezekiel 30:5), is therefore the preferred name of the `tipnr` edition, though it is rare and debated.
- **Zela (Joshua 18:28):** the word linked in the Westminster text is הָאֶלֶף, which many read as a separate town, Haeleph. The link is kept as sourced, but the word is not preferred.
- **Names STEPBible lists that look wrong:** גִּלְגָּל for `galilee-2` (see point 20), יָמָּה, "westward", for `ephron-1` (Joshua 15:9), and κέδρος, "cedar", for `kidron`. They are kept as that edition's names.
- **A name STEPBible cuts short:** מָרוֹ for `maroth`; Micah 1:12 has מָרוֹת. It is kept as the source gives it, and is that edition's only name, so it is preferred there. The names from the texts have it whole.
- **Aramaic names in STEPBible's list:** נְהַר for `euphrates` means only "river", and it is that edition's only Aramaic name, so it is preferred there. Of its two for `jerusalem`, the commoner, יְרוּשָׁלִַם, has Hebrew vowels and is preferred before יְרוּשְׁלֵם. The `wlc` edition has יְרוּשְׁלֶם.
- **Dan at Ezekiel 27:19:** both sources link וְדָן to `dan`; many read another place there, Vedan. The link is kept, and the form is not preferred.
- **Parts of names in STEPBible's list:** עֶגְלַת for `eglath-shelishiyah` (Isaiah 15:5 and Jeremiah 48:34 have עֶגְלַת שְׁלִשִׁיָּה) and מִפְקָד for `muster-gate` (Nehemiah 3:31 has שַׁעַר הַמִּפְקָד). They are kept, but are not preferred. The `wlc` edition has both names whole.
- **Names without their word for mount, valley or waters:** STEPBible lists עֵיבָל for `mount-ebal`, שָׁוֵה for `valley-of-shaveh` and מֵרוֹם for `waters-of-merom`. Such a word is preferred in the `tipnr` edition where no other place of the list has it as its name.
- **Names joined from several words** stand as in the text where the nominative is not certain: Ἐρυθρᾷ Θαλάσσῃ (Acts 7:36) and Ἀππίου Φόρου (Acts 28:15).

**To settle:** a person who reads Hebrew and Greek should check these preferred names.

## 22. River points in `maps-gazetteer-v1`

**Dataset:** `places-v1`. OpenBible.info and Wikidata give many rivers and wadis only the point where they end. Those 35 now have a point along their course instead, which is only representative: Natural Earth's line nearest to a place the river runs by, a site or structure on it, or a point up the wadi's bed traced in NASA's heights. `source_id` says whose point it is.

- Four of the Natural Earth lines used have no name there: the Karun, the Khabur, the Mujib and the Diyala. They were identified by the towns and dams they run through.
- Six sites that OpenBible.info itself places at a river's mouth stay there, among them Shihor-libnath ("mouth of the Kishon River") and Shoa ("mouth of the Tigris River").

## 23. What `maps-gazetteer-v1` leaves out, and what the gate proves of it

**Datasets:** `places-v1`, `places-mam-v1`. `integrity/gazetteer.py` derives the packs' expectations from the pinned sources by code of its own.

- **57 places of OpenBible.info have no verse**, for it lists them from other ancient writings; they are not in the packs (`places-without-verse` in `integrity/allowlist.json`). They are: Abila, Abila Lysaniou, Adasa, Adulis, Ama, Amate, Arbela, Arsinoe, Batanea, Belamon, Bether 2, Carthage, Chalcis, Charmande, Eridu, Etruria, Gath-padalla, Gergesa, Gutium, Halahha, Harhar, Hatti, Heracleopolis Magna, Heracleopolis Parva, Herod’s palace, Hilakku, Janua, Kumidi, Laash, Lydia, Madiama, Magdala, Magdalsenna, Magdolum, Merom, Nahuru, Nuhashe, Pitru, Punt, Ragmat, Salona, Saparda, Saparre, Scythia, Sparta, Sutu, Tartessos, Tegarama, Thapsacus, Thelme, Thisbe, Tjaru, Umman Manda, Upu, Uqnu, Ur 2 and Ura.
- **Four verses are not linked**, because none of the ten translations that OpenBible.info compares names the place there: Isaiah 63:11 (`red-sea-1`) and Joshua 15:19 (`gulloth-mayim`, `lower-gulloth`, `upper-gulloth`). The places themselves are in the packs.
- **Stated by the sources, and compared record by record:** every other place, its Pleiades and Wikidata ids, its English names, its verses and in how many translations of ten, and the verse numbers of the editions.
- **Worked out by the compiler:** points, the choice of a preferred name, names in Hebrew and Greek, and links to words. A check proves that each point is an open source's and not OpenStreetMap's, that no site with an open point is missing, that each name stands in its source where it says, and that each linked word has a number that STEPBible gives to a place in that verse. It does not prove that the choice between two places was right; points 20 to 22 have the doubts.

## 24. Second sample of `maps-gazetteer-v1` after the merge with main

**Datasets:** `places-v1`, `places-mam-v1`. Nothing here was hidden, relabeled or removed. The final Opus review is still pending.

Seed 20270102. Sample size 40, plus flags F1–F4. Reviewed ids: F1, F2, F3, F4, 001–040. A separate grok-4.7 pass read the same ids. Only records both passes called right are accepted.

- **Agreed right:** 001, 002, 003, 005, 006, 007, 008, 009, 010, 011, 012, 016, 017, 018, 020, 021, 022, 023, 024, 025, 026, 027, 028, 029, 030, 031, 032, 033, 034, 035, 036, 037, 038, 039, 040.
- **Agreed uncertain, kept and flagged:** F1 and 013, יְרוּשְׁלֵם, STEPBible's second Aramaic name of Jerusalem, not shown first; the pointed text has יְרוּשְׁלֶם. F4, וְדָן at Ezekiel 27:19, kept on Dan and not shown first. 004, Assyria at 2 Kings 19:37 in 1 of 10 translations. 019, חֶצְרוֹן on Hezron, standing at TIPNR's Hazor@Jos.11.1-2Ki.
- **Disagreement, kept and not accepted:** F2, נְהַר shown first for the Euphrates in STEPBible's Aramaic. F3, יְרוּשָׁלִַם shown first for Jerusalem in that edition. 014, שׇׁמְרָיִן for Samaria; the pointed text has שָׁמְרָיִן. 015, Pacatiana at 1 Timothy 6:21, which STEPBible gives from the KJV and the TR.

The Seeker run `2027-01-01-191141-maps-02-gazetteer-fix6-merge2` stopped at its weekly usage limit and checked nothing.

## 25. Merge with current main (January 2, 2027)

**Datasets:** `places-v1`, `places-mam-v1`. Nothing here was hidden, relabeled or removed. The packs did not change. This checkout holds `origin/main` `8a34ca7`. The final Opus review is still pending.

The flags of point 24 stay: F1, F4, 004, 013 and 019 uncertain; F2, F3, 014 and 015 disagreed between the two review passes. Source values are unchanged. No new sample was drawn, because the records did not change.
