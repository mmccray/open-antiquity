# Who Is He: Attribution

One SQLite file, compressed with xz, that says for the verbs, pronouns and pronoun suffixes of the
Hebrew Bible and the Greek New Testament which word they refer to. It is licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The makers of the sources do not endorse
this project or the changes made.

| What | Source | License | Changes |
|---|---|---|---|
| Hebrew subjects and referents, word ids, parts of speech | MACULA Hebrew Linguistic Datasets, available at https://github.com/Clear-Bible/macula-hebrew/, commit `47db250`. © 2022-2024 Biblica, Inc. | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Only `subjref` and `participantref` taken. Their targets renumbered to the current word ids; links that point at their own word, or at a word that cannot be placed, left out |
| Greek subjects and referents, word ids, parts of speech | MACULA Greek Linguistic Datasets, available at https://github.com/Clear-Bible/macula-greek/, commit `8423afe`. © 2022-2024 Biblica, Inc. | CC BY 4.0 | Only `subjref` and `referent` taken; links with a target left unsaid, or to their own word, left out |
| Hebrew parts of speech, by way of MACULA | [Open Scriptures Hebrew Bible](https://github.com/openscriptures/morphhb) | CC BY 4.0 | Reduced to nine kinds |
| Greek word order and count, by way of MACULA | [SBL Greek New Testament](https://github.com/Faithlife/SBLGNT). © 2010 Society of Biblical Literature and Logos Bible Software | CC BY 4.0 | No text included |

Not included: MACULA's fields from the United Bible Societies (`sdbh`, `lexdomain`, `coredomain`,
`contextualdomain`, `ln`, `domain`), which it has by permission, and its word senses.

Places in the table `reader` count the words of [Miqra according to the
Masorah](https://he.wikisource.org/wiki/מקרא_על_פי_המסורה) and of the SBL Greek New Testament. The pack
holds no words of either text, or of any translation.
