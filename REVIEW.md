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
- `models-v1` and `models-v2` do not give the versions or download dates of the Sketchfab and MakeHuman originals.
- `textual-notes-v1` does not give the revision of Miqra according to the Masorah that its verse numbers follow.

## 5. How models were tied to Hebrew words

The model releases do not say who or what chose the Strong's number of each model, so the catalog says `unstated`.

## 6. `atlas-levant-v1`

The release description was corrected on December 30, 2026 to ODbL 1.0 with OpenStreetMap attribution. Excluded from the catalog: its tiles contain OpenStreetMap data (ODbL 1.0) and Copernicus DEM data, though its manifest says CC BY 4.0. The atlas channel already points at `atlas-levant-v2`. The old release stays online for older apps.

## 7. Releases without a channel

No channel points at `new-testament-v1` or `models-v2`. For `models-v2` this is on purpose. `linked-v1` has been replaced by `linked-v2`.
