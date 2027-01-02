# The data integrity gate

It catches a program, a person or a coding agent that drops, hides, relabels or softens what a source says. It needs only
Python 3's standard library: no network, no packages, no model, no vendor.

    python3 integrity/check.py                    # what CI runs
    python3 integrity/check.py --packs FOLDER     # also reads every pack in FOLDER, record by record

## How it works

A pack is read as records: a kind of record, its own name, its labels (speaker, edition, licence, confidence), whether it is shown,
and its words. `gate.py` counts them and adds up their SHA-256, record by record. The sums do not depend on the order, can be added
and taken away, and tell a record that was lost, one put in its place, and two that have exchanged labels.

    what the sources say  -  what the allowlist takes off  +  what it puts there  =  what the pack holds

| File | What it is | Who writes it |
|---|---|---|
| `expected/PACK.json` | what the sources say, and the sums of each allowlist rule | `derive.py`, when a person runs it with the sources |
| `expectations.tsv` | the hash of each of those files, with a date and a reason | the same |
| `allowlist.json` | every rule by which a pack is otherwise than its sources: packs, number of records, reason, date, document | a person |
| `built/PACK.json` | what the pack holds, and the SHA-256 of the unpacked pack | `check.py --record`, only for a pack that is right |
| `registry.json` | every pack, where it is named, and the files that pin its sources | a person |

The check fails if a pack, a manifest or a registry entry is missing; if a channel or a release is not registered; if a built manifest is of
another file than the release's `manifest.tsv` names; if the pinned sources have changed since the expectations were derived; if the
expectations have changed and `expectations.tsv` does not say why; and if the two differ in anything but what the allowlist says. A published
release with a known fault may be named in the registry (`faulty`), by its hash and with a reason, while its correction waits; the check
prints the fault each time.
The packs are not in git: their built manifests are bound to them by hash. Each compiler here reads what it has made before it ends,
and refuses to end well if anything is wrong.

**What it cannot do.** Someone who may change every file here can change the expectations too. The gate makes that visible: it takes
a change to `expected/`, `expectations.tsv` and mostly `allowlist.json`, each with a reason and a date. Read those three in every review.
CI also takes a built manifest's word for a pack that it does not hold; `--packs` does not.

## The allowlist

An entry names its packs, the number of records, its reason, its date and the document that records the restriction. Its sums are in the
expectations, so it allows those very records and no others. Only a licence hold, a wrong or uncertain link, or a duplicate may
**hide** a record. Nothing may be dropped, hidden, relabeled or reworded for its theology or viewpoint: an entry that gives such a
reason is refused, and so is one that only seems to. The list of words is in `gate.py` (`VIEWPOINT`); a person still has to read the reasons.

## Where each expectation comes from

`derive.py` reads only the sources, never the pack, and has its own code: it does not call the compilers. Two kinds of record:

- **stated**: the source has the record itself: text, labels, notes, links, credits.
- **computed**: a compiler works it out, and no source says it. Its expectation is taken from the release that was approved, after a proof that
  each record stands on the sources' own. `computed` in the file names these.

| Pack | Where it was derived | Stated by the sources | Computed |
|---|---|---|---|
| `philo` | here, `derive.py philo` | works, sections (First1KGreek's TEI) | citations and the withheld ones; proof: their section is there |
| `philo-whole`, `philo-exchange` | here | | every row of the importer's own two forms; proof: every section has the edition's words, every note is in it, every citation is on a section |
| `hexapla` | here, `derive.py hexapla` | footnotes in Latin and English (Field's pages) | entries, readings, translators; proof: their words stand on their page |
| `linked-*`, `rashi*`, `textual-notes`, `related-passages`, `who-is-he`, `field-guide`, `parallel-passages`, `nt-*` | in the app's private repository, from the public sources each release names | text, labels, notes, links | places of words in the app's text, dictionary matches |
| `hebrew-dictionary*` | here, `derive.py hebrew-dictionary` and `hebrew-dictionary-septuagint` (`hebrew_dictionary.py`) | senses, simplified definitions with their label, links, renderings, credits (the dataset's lines) | |
| `places`, `place-names`, `place-links`, `place-names-mam`, `place-links-mam` | here, `derive.py maps` (the two `-mam` packs need the app's file of the Hebrew text) | OpenBible.info: places, other ids, English names, verses with their share of ten translations; STEPBible's tagged texts: verse numbers (`gazetteer.py`) | points, preferred names, names in Hebrew and Greek, linked words; proof: each point is an open source's, each name stands in its source where it says, each word has the number of a place there |
| `peshitta*` | here, `derive.py peshitta` (`peshitta.py`) | Syriac verse words (CrossWire `Peshitta` 2.0 and `text-fixes.tsv`) | `about` metadata, `gloss` entries, transliteration, vowels, and verse mapping; proof: verse set and Syriac words match source |
| `models*`, `atlas` | here | | the release's row for each file: maker, licence, address, hash |

## A new pack

BSB, KJV or any other. Until this is done the check fails, for `channels/` or `catalog/releases/` has one that the registry does not know.

1. `registry.json`: its channel's pointer (or, without a channel, its manifest), its reader and the files here that pin its sources.
2. `readers.py`: a reader, which turns its tables into records. Every label goes into `labels`, every text into `texts`, and a flag that hides into `shown`.
3. `derive.py`: a derivation from the sources, with code of its own.
4. `allowlist.json`: an entry for each thing the pack leaves out.
5. The compiler ends with `check.compiled(FOLDER, CHANNEL)`.
6. `python3 -I integrity/derive.py CHANNEL --sources SOURCES.json --packs FOLDER --write "REASON"`.

A new release of an old pack takes step 6 if its sources changed, else `python3 integrity/check.py --record FOLDER`, with the downloaded packs in `FOLDER`.
Earlier releases of a channel need nothing more.

`gate.py`, `check.py`, `readers.py` and `gazetteer.py` are the same files here and in the app's repository: change both.
