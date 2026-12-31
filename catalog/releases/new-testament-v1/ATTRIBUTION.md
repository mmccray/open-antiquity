# New Testament Texts: Attribution

Two New Testaments for Miqra, a Hebrew Bible reader, each one SQLite file compressed
with xz. Built by Miqra's `scripts/nt/`. The files as published here are under CC BY 4.0;
the sources keep their own terms, and none of their makers endorses this project or the
changes made.

## Greek (`nt-sblgnt.sqlite.xz`)

| What | Source | Licence | Changes |
|---|---|---|---|
| Text | [SBL Greek New Testament](https://github.com/Faithlife/SBLGNT), commit `736fdc7`. © 2010 Society of Biblical Literature and Logos Bible Software | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Taken by way of MACULA Greek. Critical signs left out, except the double brackets; one sign of elision; paragraphs that begin inside a verse left out; a note set above disputed passages |
| Lemmas, morphology | MACULA Greek Linguistic Datasets, available at https://github.com/Clear-Bible/macula-greek/, commit `8423afe` | CC BY 4.0 | Parsing spelled in words; lemmas matched to dictionary entries |
| Glosses | [Berean Interlinear Bible](https://berean.bible/) by way of MACULA; Cherith Glosses © 2023 Cherith Analytics where it has none | Public domain; CC BY 4.0 | None |
| Dictionary entries | [STEPBible.org](https://www.stepbible.org/), Tyndale House Cambridge: TBESG and TFLSJ, commit `5de0a47` | CC BY 4.0 | Cut to length, markup removed |

MACULA's `domain` and `ln` fields (UBS MARBLE) are not included: it has them by permission.

## Hebrew (`nt-salkinson.sqlite.xz`)

| What | Source | Licence | Changes |
|---|---|---|---|
| Text | Salkinson and Ginsburg's Hebrew New Testament, from [eBible.org](https://ebible.org/details.php?id=hebsg) | Public domain | Points put in one order; stray Latin letters and labels of another numbering removed; book titles written anew |
| Dictionary numbers | [Hebrew New Testament as an Alignment Source](https://github.com/bcv-commons/hebrew-nt-source) v0.7, bcv-commons, trained on [MACULA Hebrew](https://github.com/Clear-Bible/macula-hebrew), Clear Bible / Biblica | CC BY 4.0 | Only those the Hebrew Bible bears out are kept |
| Glosses, parsing | [STEPBible.org](https://www.stepbible.org/), Tyndale House Cambridge | CC BY 4.0 | Looked up by the pointed form in the Hebrew Bible |

The Hebrew word data is made by machine and no person has checked it.
