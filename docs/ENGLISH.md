# The Berean Standard Bible and the King James Version

`tools/english/` compiles two English Bibles, Old and New Testaments, into one pack each. Every verse keeps the number its translation prints, and the pack says which verse of the Hebrew or Greek it is.

| Part | License | Used |
|---|---|---|
| Berean Standard Bible (BSB): `bsb.txt`, `bsb_usfm.zip`, `bsb_tables.tsv` from [berean.bible](https://berean.bible/downloads.htm) | Public domain | yes |
| Berean Interlinear Bible, `bib.docx` | Public domain | no; it has the New Testament only and is laid out for print. The tables have the same kind of data for both Testaments |
| King James Version (KJV), [eBible.org eng-kjv2006](https://ebible.org/find/details.php?id=eng-kjv2006), 66 books | Public domain; see [REVIEW.md](../REVIEW.md) for the United Kingdom | yes |
| The Strong's numbers in that edition | Not stated apart from the text's | no |
| Verse numbers and word places of Miqra according to the Masorah (Hebrew Wikisource) | CC BY-SA 4.0 | yes, no words of it |
| Verse numbers and word places of the SBLGNT | CC BY 4.0 | yes, no words of it |

The Bible texts stay in the public domain. The tables `map` and `link` are CC BY-SA 4.0. `tools/english/sources.json` has the addresses, dates, checksums and the publishers' own words about their licenses. `tests/fixtures/english/` holds short public-domain excerpts.

## Build

Python 3.9 or later, nothing else. Put the downloads and the result outside this repository. The last three files are the databases of Miqra's texts, with a table `verses` of `book_id`, `chapter`, `verse_num` and `text`. The two New Testaments are those of [new-testament-v1](https://github.com/mmccray/open-antiquity/releases/tag/new-testament-v1), unpacked. The Hebrew Bible is Miqra according to the Masorah; the packs' table `meta` has the checksum of the text used.

```sh
python3 -I tools/english/compile_english.py --bsb ../bsb --kjv ../kjv --tanakh ../tanakh.sqlite \
  --greek ../nt-sblgnt.sqlite --hebrew-nt ../nt-salkinson.sqlite --out ../english-out
```

It takes one to two minutes and uses no network. A download that differs from `sources.json` is refused, and so is any USFM marker the compiler does not know. Two runs on the same computer give the same files byte for byte. Another version of SQLite or xz may give another checksum with the same contents.

| Result | Contents |
|---|---|
| `bsb-v1/`, `kjv-v1/` | The releases: the pack, manifests, credits, licenses |
| `pointers/` | A file for an app that ships with the address of a release. No channel is published |
| `english-verses.tsv` | Every verse that is not simply the verse of the same number. A copy is in [`tools/english/`](../tools/english/english-verses.tsv), under CC BY-SA 4.0 |
| `report.json` | Counts, and every verse and word that could not be placed |

## The format

One SQLite file for each translation, compressed with xz. An app can open it as it is, ask for one verse without reading the rest, and check it with one checksum. USFM alone would need a parser in every app, and JSON would have to be read whole.

A verse is `book * 1000000 + chapter * 1000 + verse`. Books 0 to 38 are the Tanakh in Hebrew order, from Genesis to Chronicles; 100 to 126 are the New Testament. Places in a text are Unicode code points from 0. The table definitions, with comments, are in `compile_english.py`.

| Table | Contents |
|---|---|
| `verse` | The words of each verse, by the translation's own number |
| `map` | Which Hebrew or Greek verses it is, and which part of the English each one is |
| `line`, `heading`, `note`, `span` | Paragraphs and lines of poetry, headings, footnotes, and marked words (added words, the divine name, words of Jesus) |
| `piece` | The source's USFM, whole. The pieces of a book put end to end are its file (for the KJV, without the Strong's numbers) |
| `word`, `form`, `parsing` | BSB only: the Hebrew, Aramaic or Greek word behind each piece of the English, from the translation tables |
| `link` | BSB only: the place of that word in Miqra's text |
| `book`, `meta`, `source` | Names, credits, licenses, checksums |

Text, punctuation and labels are as the sources give them, such as `LORD`, `¶` and the BSB's headings. The words of the BSB come from `bsb.txt`. The structure comes from the USFM, whose conversion has small slips in blanks and signs.

## Verse numbers

| `relation` | Meaning | BSB | KJV |
|---|---|---|---|
| `same` | The verse of the same number | 29,044 | 29,008 |
| `renumbered` | One verse of another number, as Malachi 4:1 is 3:19 and Joel 2:28 is 3:1 | 1,925 | 1,927 |
| `split` | Parts of two or more verses, as Psalm 3:1 is its title (3:1) and 3:2 | 68 | 68 |
| `joined` | One of several English verses in one verse, as Exodus 20:13-16 are 20:13 | 40 | 56 |
| `split+joined` | Both | 24 | 42 |
| `absent` | Not in the Hebrew text: Nehemiah 7:68 | 1 | 1 |

Every one of the 31,102 English verses of each translation is in `map`, the parts of a verse are together the whole verse, and no Hebrew or Greek verse is left without its English. Where the words of two verses are mixed in the English (4 in the BSB, 6 in the KJV), both are named and `start` and `end` are empty.

`basis` says how it is known. `words`: a program compared the source words of the BSB's tables with Miqra's text. The KJV follows the BSB where both divide the text alike. `read`: an AI (Claude) read the verse; the 59 verses of the KJV are in `kjv-verses.tsv`. `number`: one side has no words there, so only the number was compared.

## Word links

The BSB's tables say which English belongs to which source word. A program then looked for each of the 443,626 words in Miqra's text, by letters and order: all but 627 were found. One word can have several links and several words one, and `how` says why:

| `how` | Meaning | Links |
|---|---|---|
| `same` | The same letters | 441,708 |
| `spelling` | A word spelled another way | 1,104 |
| `joined` | One word there and two here, or the reverse | 210 |
| `pair` | Miqra prints a word as written and as read; the tables have one of the two | 1,091 |

A place is the verse, the word in its text split at spaces, and the part of that word split at maqafs, all from 0, as in [who-is-he-v1](https://github.com/mmccray/open-antiquity/releases/tag/who-is-he-v1). **No person has checked the maps or the links.** The KJV has no word links, because none were found under clear terms and none were made up.
