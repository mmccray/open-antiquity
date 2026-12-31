# Parallel passages: Attribution

One SQLite file, compressed with xz: passages that stand twice in the Hebrew Bible, joined word by word; what is
written and what is read; places where editions differ, with their notes; and how each word form is spelled, book by book.

The file as a whole is under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), for parts of it are. Every
record names its own source and licence, in the tables `source` and `made`:

| Part | Tables | Licence |
|---|---|---|
| Parallel passages, their words and differences; spellings | `parallel`, `pair`, `aligned`, `difference`, `spelling_form`, `spelling` | CC BY 4.0 |
| Ketiv and qere of the Leningrad codex, and notes on its text | `variant` with a `ref` in `kq:`, `note` in `oshb-notes` | CC BY 4.0 |
| Ketiv and qere, readings and notes of Miqra according to the Masorah | `variant` in `mam-kq:` and `mam-text:`, `note` in `mam-notes`, `reading` | CC BY-SA 4.0 |
| Which of the textual notes speaks of a difference | `treats` | CC BY-SA 4.0 |
| Places of words, counted in Miqra according to the Masorah | `word` | CC BY-SA 4.0 |

[Miqra according to the Masorah](https://en.wikisource.org/wiki/User:Dovi/Miqra_according_to_the_Masorah#beginning) is by
Hebrew Wikisource.

A program made the links. Claude (AI) set the limits of 249 passages and read the doubtful pairs; the table `made`
says which. **No person has checked anything here.** Links it was unsure of are marked (`sure`): `place` is another word
that stands in the same place, not the same word.

None of the authors, editors or publishers named here endorses this project or the changes made.

| Source | By | Licence | Version | Credit | Changed |
|---|---|---|---|---|---|
| MACULA Hebrew Linguistic Datasets (Westminster Leningrad Codex text) | Clear Bible / Biblica, Inc. | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | [47db250bd55d0d8577f2a94fba114ef16c35b23c](https://github.com/Clear-Bible/macula-hebrew) | MACULA Hebrew Linguistic Datasets, available at https://github.com/Clear-Bible/macula-hebrew/. © 2022-2024 Biblica, Inc. Includes the Westminster Leningrad Codex, Open Scriptures Hebrew Bible morphology (CC BY 4.0), Groves Center syntax (CC BY 4.0) and Cherith Glosses © 2022 Cherith Analytics (CC BY 4.0). | Only the columns named in src/fetch.py are kept. The greek, greekstrong, sdbh, lexdomain, contextualdomain, coredomain, sensenumber, frame, subjref and participantref columns are never read. |
| Miqra according to the Masorah | Seth (Avi) Kadish, with Erel Segal-Halevi and Benjamin Denckla; Hebrew Wikisource | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | [https://github.com/bdenckla/MAM-basics, folder MAM-parsed, commit ee74ff5dacd5e08fc74d4102fb9496fdc02fb84b](https://en.wikisource.org/wiki/User:Dovi/Miqra_according_to_the_Masorah) | Hebrew Wikisource, Miqra according to the Masorah, https://en.wikisource.org/wiki/User:Dovi/Miqra_according_to_the_Masorah, CC BY-SA 4.0. | Taken from it: the notes on the text, ketiv and qere, and the places where its letters or vowels differ from MACULA's text, joined to MACULA's words. The wording of the notes is unchanged; their templates are written out as plain text. |
| Parallel passages of the Hebrew Bible, word by word | Miqra Linked Data | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | this repository | Miqra Linked Data, CC BY 4.0. Hebrew words from MACULA Hebrew (CC BY 4.0) and the Westminster Leningrad Codex (public domain). |  |
| Open Scriptures Hebrew Bible (Westminster Leningrad Codex) | Westminster Hebrew Institute; Open Scriptures Hebrew Bible project | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | [commit db6c5c9b46b8f39346f10915ddb1a70dcd429901](https://github.com/openscriptures/morphhb) | Original work of the Open Scriptures Hebrew Bible available at https://github.com/openscriptures/morphhb, CC BY 4.0. The text of the Westminster Leningrad Codex is in the public domain. | Taken from it: what is written where it differs from what is read (ketiv), and the notes on the text, joined to MACULA's words. The slashes between prefix, stem and suffix are left out. |
| Textual notes: Hebrew Old Testament Text Project (Open Antiquity) | United Bible Societies; Open Antiquity | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | [textual-notes-v1, sha256 7935a91031885fd0a8549820f8aaf3a5b92930b7d89a9d68473bac5b00ab20de](https://github.com/mmccray/open-antiquity/releases/tag/textual-notes-v1) | Preliminary and Interim Report on the Hebrew Old Testament Text Project © United Bible Societies 1973-1980, 2003-2023, CC BY-SA 4.0; compiled by Open Antiquity. | Notes tied to words. Readings repeated in French and the lists of modern translations are left out. |

For all of them, by Miqra: verses numbered, and words placed, as in the app's text; the textual notes themselves left
out, for they are a release of their own (textual-notes-v1).
