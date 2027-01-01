"""Compile the Hebrew-to-Hebrew dictionary made from Metzudat Zion into FOLDER/hebrew-dictionary-v1 and FOLDER/hebrew-dictionary-septuagint-v1.

  python3 tools/hebrew-dictionary/compile_dictionary.py --dictionary DIST --out FOLDER

DIST is the built dataset that sources.json pins, file by file. The first release has two packs: one of public-domain and CC BY 4.0 records, and
one with the renderings of Targum Onkelos, which are CC BY-SA 4.0. The renderings of the Septuagint are a release of their own, for the license of
their source, lxx-morph, is not settled (REVIEW.md, item 1). Nothing is left out or reworded. docs/HEBREW-DICTIONARY.md describes them."""
import argparse
import hashlib
import json
import lzma
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from oalib import MAX_FILE_SIZE  # noqa: E402

COLUMNS = ("id", "title", "file", "url", "sha256", "size", "unpacked_sha256", "unpacked", "license")
# release -> its packs: {name: (pack of the dataset, title, license)}
RELEASES = {"hebrew-dictionary": {"hebrew-dictionary": ("open", "Hebrew dictionary from Metzudat Zion", "Public domain; CC BY 4.0"),
                                  "hebrew-dictionary-onkelos": ("sharealike", "Hebrew dictionary: renderings of Targum Onkelos", "CC BY-SA 4.0")},
            "hebrew-dictionary-septuagint": {"hebrew-dictionary-septuagint": ("open", "Hebrew dictionary: renderings of the Septuagint", "CC BY 4.0")}}
SEPTUAGINT = "lxx"
HIS = "sefaria-metzudat-zion"
LABEL = "Simplified definition written by AI from Metzudat Zion's explanation. These are not his words."
SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE source (id TEXT PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL, license TEXT NOT NULL, url TEXT NOT NULL, version TEXT NOT NULL,
    attribution TEXT NOT NULL, changes TEXT NOT NULL);
CREATE TABLE version (id TEXT PRIMARY KEY, title TEXT NOT NULL, language TEXT NOT NULL, source TEXT NOT NULL, license TEXT NOT NULL);
-- A headword. A verb has one entry for each binyan.
CREATE TABLE entry (id TEXT PRIMARY KEY, lemma TEXT NOT NULL, binyan TEXT NOT NULL, strong TEXT NOT NULL, pos TEXT NOT NULL, language TEXT NOT NULL, source TEXT NOT NULL);
-- A sense in his own words: definition is the first explanation, wordings the others. kind: meaning, or derivation where he names a root.
CREATE TABLE sense (id TEXT PRIMARY KEY, entry TEXT NOT NULL, n INTEGER NOT NULL, kind TEXT NOT NULL, definition TEXT NOT NULL, wordings TEXT NOT NULL,
    source TEXT NOT NULL, license TEXT NOT NULL);
CREATE INDEX sense_entry ON sense(entry, n);
-- Written by AI from a sense, and never in place of it. label says so, and must be shown with the text.
CREATE TABLE simplified (id TEXT PRIMARY KEY, sense TEXT NOT NULL, text TEXT NOT NULL, label TEXT NOT NULL, method TEXT NOT NULL, maker TEXT NOT NULL, license TEXT NOT NULL);
-- Which comment gives which sense, with his words.
CREATE TABLE explains (id TEXT PRIMARY KEY, comment TEXT NOT NULL, sense TEXT NOT NULL, quote TEXT NOT NULL, confidence TEXT NOT NULL, basis TEXT NOT NULL,
    method TEXT NOT NULL, maker TEXT NOT NULL, license TEXT NOT NULL);
CREATE INDEX explains_sense ON explains(sense);
-- The sense of a part of a word of the Hebrew Bible (MACULA's id), where he comments on it.
CREATE TABLE fits (id TEXT PRIMARY KEY, part TEXT NOT NULL, sense TEXT NOT NULL, basis TEXT NOT NULL, method TEXT NOT NULL, maker TEXT NOT NULL, license TEXT NOT NULL);
CREATE INDEX fits_part ON fits(part);
-- A usual word for the entry in an ancient version: in `count` of the `counted` places.
CREATE TABLE rendering (id TEXT PRIMARY KEY, entry TEXT NOT NULL, version TEXT NOT NULL, n INTEGER NOT NULL, form TEXT NOT NULL, forms TEXT NOT NULL, count INTEGER NOT NULL,
    counted INTEGER NOT NULL, places TEXT NOT NULL, source TEXT NOT NULL, method TEXT NOT NULL, maker TEXT NOT NULL, license TEXT NOT NULL);
CREATE INDEX rendering_entry ON rendering(entry, version, n);
"""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def pinned(folder, files):
    """Every source file, which must be the very one that is pinned, and no other beside them."""
    there = {p.relative_to(folder).as_posix() for p in folder.glob("*/*.jsonl")}
    if there != set(files):
        raise SystemExit("not the files that are pinned: %s" % ", ".join(sorted(there ^ set(files))))
    out = []
    for name in sorted(files):
        data = (folder / name).read_bytes()
        if sha256(data) != files[name]:
            raise SystemExit("%s: not the file that is pinned" % name)
        out += [dict(json.loads(line), pack=Path(name).stem) for line in data.decode("utf-8").splitlines()]
    return out


def tables(records, pack, meta):
    """{table: rows} of one pack."""
    greek = meta["id"] == "hebrew-dictionary-septuagint"
    kind = {}
    for r in records:
        kind.setdefault(r["table"], []).append(r)
    his = [r for r in kind["sense"] if r["source"] == HIS]
    senses = {r["id"] for r in his}
    shown = [r for r in kind["rendering"] if r["pack"] == pack and (r["text"] == SEPTUAGINT) == greek]
    out = {"meta": sorted(meta.items()), "sense": [], "simplified": [], "explains": [], "fits": [],
           "rendering": [(r["id"], r["entry"], r["text"], r["n"], r["form"], r.get("forms") or "", r["count"], r["counted"], r["places"], r["source"], r["method"], r["maker"], r["license"])
                         for r in shown]}
    entries, used = {r["entry"] for r in shown}, {r["source"] for r in shown}
    if pack == "open" and not greek:
        entries |= {r["entry"] for r in his}
        used |= {HIS, "linked"}
        out["sense"] = [(r["id"], r["entry"], r["n"], r["kind"], r["definition"], r["glosses"], r["source"], r["license"]) for r in his]
        out["simplified"] = [(r["id"], r["of"], r["text"], LABEL, r["method"], r["maker"], r["license"]) for r in kind["adaptation"] if r["of"] in senses]
        for r in kind["link"]:
            if r["to_id"] not in senses:
                continue
            if r["type"] == "defines":
                out["explains"].append((r["id"], r["from_id"], r["to_id"], r["quote"], r["confidence"], r["basis"], r["method"], r["maker"], r["license"]))
            elif r["type"] == "sense":
                out["fits"].append((r["id"], r["from_id"], r["to_id"], r["basis"], r["method"], r["maker"], r["license"]))
    out["entry"] = [(r["id"], r["lemma"], r.get("binyan") or "", r["strong"], r.get("pos") or "", r["language"], r["source"]) for r in kind["entry"] if r["id"] in entries]
    used |= {"macula"}
    versions = {r["text"] for r in shown}
    out["version"] = sorted({(r["id"], r["title"], r["language"], r["source"], r["license"]) for r in kind["text"] if r["id"] in versions})
    out["source"] = sorted({(r["id"], r["title"], r["author"], r["license"], r.get("url") or "", r.get("version") or "", r.get("attribution") or "", r.get("changes") or "")
                            for r in kind["source"] if r["id"] in used})
    return out


def write_sqlite(path, content):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("PRAGMA page_size = 4096; PRAGMA journal_mode = OFF;" + SCHEMA)
        for table, rows in sorted(content.items()):
            if rows:
                db.executemany("INSERT INTO %s VALUES (%s)" % (table, ",".join("?" * len(rows[0]))), sorted(rows))
        db.commit()
        db.execute("VACUUM")


def build(dist, out, name, sources=None, number=1):
    """Write the release `name` into `out`, which must not exist yet; the rows of its manifest come back."""
    sources = sources or json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    if out.exists():
        raise SystemExit("%s exists; name a new folder" % out)
    records = pinned(dist, sources["files"])
    out.mkdir(parents=True)
    rows = []
    for id, (pack, title, license) in RELEASES[name].items():
        meta = {"id": id, "title": title, "license": license, "dataset": sources["revision"], "simplified_label": LABEL if id == "hebrew-dictionary" else ""}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pack"
            write_sqlite(path, tables(records, pack, meta))
            raw = path.read_bytes()
        packed = lzma.compress(raw, preset=9 | lzma.PRESET_EXTREME)
        if len(packed) >= MAX_FILE_SIZE:
            raise SystemExit("%s is too large" % id)
        file = id + ".sqlite.xz"
        (out / file).write_bytes(packed)
        rows.append(dict(zip(COLUMNS, [id, title, file, file, sha256(packed), len(packed), sha256(raw), len(raw), license])))
    table = "".join("\t".join(map(str, r)) + "\n" for r in [COLUMNS, *(r.values() for r in rows)])
    (out / "manifest.tsv").write_bytes(table.encode())
    (out / "manifest.json").write_text(json.dumps({"version": 1, "release": number, "packs": rows}, indent=2) + "\n", encoding="utf-8")
    for notice in ("ATTRIBUTION.md", "LICENSES.txt"):
        shutil.copyfile(HERE / "release" / name / notice, out / notice)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dictionary", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if any((q / ".git").exists() for q in [a.out.resolve(), *a.out.resolve().parents]):
        raise SystemExit("--out is inside a git checkout; compiled data does not belong in git")
    for name in RELEASES:
        for row in build(a.dictionary, a.out / (name + "-v1"), name):
            print(row["file"], row["size"], row["unpacked"], row["sha256"])
    # The gate of integrity/README.md: nothing lost, hidden, relabeled or changed.
    sys.path.insert(0, str(HERE.parent.parent / "integrity"))
    from check import compiled
    for name in RELEASES:
        compiled(a.out / (name + "-v1"), name)


if __name__ == "__main__":
    main()
