# Hebrew dictionary from Metzudat Zion

*Metzudat Zion* (David and Yechiel Hillel Altschuler, 18th century) explains words of the Prophets and Writings in Hebrew. Here his explanations are gathered into a dictionary, word by word, in his own words.

```sh
python3 tools/hebrew-dictionary/compile_dictionary.py --dictionary DIST --out ../hebrew-dictionary
```

`DIST` is the built dataset. [`tools/hebrew-dictionary/sources.json`](../tools/hebrew-dictionary/sources.json) pins its commit and the SHA-256 of every file. The repository that builds it is not public yet, so the packs can be read and checked here but not rebuilt from Sefaria. The same files always give the same bytes.

## The releases

| Release | Pack | Holds | License |
|---|---|---|---|
| `hebrew-dictionary-v1` | `hebrew-dictionary` | 8,712 senses of 5,451 entries in his words; 871 simplified definitions; renderings of the Targums to the Prophets, Writings and Chronicles and of the Vulgate | Public domain; CC BY 4.0 |
| `hebrew-dictionary-v1` | `hebrew-dictionary-onkelos` | 2,370 renderings of Targum Onkelos | CC BY-SA 4.0 |
| `hebrew-dictionary-septuagint-v1` | `hebrew-dictionary-septuagint` | 1,494 renderings of the Septuagint | CC BY 4.0 by its source's label, [not settled](../REVIEW.md) |

## Tables

- `entry`: a headword, with its Strong's number. A verb has one entry for each binyan.
- `sense`: one meaning he gives. `definition` is his first explanation and `wordings` the others, unchanged. `kind` is `meaning`, or `derivation` where he only names a root.
- `simplified`: a shorter, pointed definition of a sense, **written by AI, not by him**. `label` says so. Show it with the text.
- `explains`: which comment gives which sense, with his words.
- `fits`: the sense of a word of the Hebrew Bible where he comments on it, by MACULA's word id.
- `rendering`: a usual word for the entry in an ancient version, in `count` of the `counted` places.
- `source`, `version`, `meta`: credits, licenses and versions.

`method` and `maker` in each row say who made it: a program or an AI. No person has checked the links or the simplified definitions. [REVIEW.md](../REVIEW.md) says how they were checked.
