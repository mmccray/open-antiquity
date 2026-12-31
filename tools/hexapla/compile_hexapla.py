#!/usr/bin/env python3
"""Compile Field's Origenis Hexaplorum quae supersunt (1875) from mitkin89/field-hexapla.

  python3 -I tools/hexapla/compile_hexapla.py --source CHECKOUT --out FOLDER

CHECKOUT is the source at the commit in sources.json; any other content stops the build. No network, and
nothing is published. FOLDER must not be inside a git checkout. It gets
  hexapla-v1/        the pack in this repository's form: SQLite in xz, manifests, credits, channel file
  field-hexapla/     the same data as JSON lines for Miqra, a separate folder that can be removed
  report.json        counts, entries without a verse, and everything that was moved or decided
docs/HEXAPLA.md describes both forms.
"""
import argparse
import csv
import hashlib
import io
import json
import lzma
import re
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import attribution  # noqa: E402
import field_source  # noqa: E402

NAME, TITLE, LICENSE = "hexapla", "Field's Hexapla: the ancient Greek versions", "CC BY 4.0"
RELEASES = "https://github.com/mmccray/open-antiquity/releases/download"
COLUMNS = ["id", "title", "file", "url", "sha256", "size", "unpacked_sha256", "unpacked", "license"]
MAX_FILE_SIZE = 50 * 1000 * 1000
THREE = ("aquila", "symmachus", "theodotion")
SCANS = {1: "origenhexapla01unknuoft", 2: "origenhexapla02unknuoft"}
VOLUME_2 = {"JOB", "PSA", "PRO", "ECC", "SNG", "ISA", "JER", "LAM", "EZK", "DAN", "HOS", "JOL", "AMO", "OBA",
            "JON", "MIC", "NAM", "HAB", "ZEP", "HAG", "ZEC", "MAL"}

TRANSLATORS = {  # identifier: (name, what Field means by it)
    "aquila": ("Aquila", "Ἀ."),
    "symmachus": ("Symmachus", "Σ."),
    "theodotion": ("Theodotion", "Θ."),
    "septuagint": ("Septuagint", "Ο΄. The Seventy, with Origen's signs ※ and ÷ where Field has them"),
    "other-copies": ("Other copies of the Septuagint", "Alia exempl."),
    "lucian": ("Lucian's edition of the Septuagint", "Λ."),
    "quinta": ("Quinta, the fifth version", "Ε΄."),
    "sexta": ("Sexta, the sixth version", "Ϛ΄. or S΄."),
    "septima": ("Septima, the seventh version", "Ζ΄."),
    "the-three": ("The three together", "Οἱ Γ΄. Not divided among Aquila, Symmachus and Theodotion"),
    "the-rest": ("The others", "Οἱ λοιποί. Field does not say which"),
    "all": ("All the versions", "Πάντες"),
    "anonymous": ("Unnamed", "Ἄλλος, Ἄλλοι, Ἕτερος, Οἱ ἄλλοι"),
    "hebrew": ("The Hebrew", "Ὁ Ἑβραῖος, a source the church fathers quote"),
    "hebrew-text": ("The Hebrew text", "Τὸ Ἑβραϊκόν"),
    "hebr": ("Hebr.", "Ἑβρ. Field does not say whether he means the source or the text"),
    "syrian": ("The Syrian", "Ὁ Σύρος"),
    "samaritan": ("The Samaritan", "Τὸ Σαμαρειτικόν"),
    "josephus": ("Josephus", "Ἰώσηπος"),
    "origen": ("Origen", "Ὠριγένης"),
    "scholion": ("Scholion, an old marginal note", "Schol."),
    "double-reading": ("A second reading in the same source", "Διπλῆ γραφή"),
    "uncertain": ("Uncertain", "A name that Field doubts or puts in brackets; the label keeps it"),
    "unlabeled": ("No name", "Words Field gives to nobody, mostly lists of the Septuagint's signs"),
}

SCHEMA = """
    CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
    CREATE TABLE book (id INTEGER PRIMARY KEY, usfm TEXT NOT NULL, osis TEXT NOT NULL, english TEXT NOT NULL);
    CREATE TABLE translator (id TEXT PRIMARY KEY, name TEXT NOT NULL, meaning TEXT NOT NULL) WITHOUT ROWID;
    CREATE TABLE entry (               -- one Hebrew lemma of Field's with all its readings
        id        INTEGER PRIMARY KEY,
        key       TEXT NOT NULL UNIQUE,-- 'GEN.1.3.1'; 'DAN.unplaced.4' without a verse
        book      INTEGER NOT NULL,
        verse     INTEGER,             -- book * 1000000 + chapter * 1000 + verse; NULL: no verse in the Hebrew Bible
        rank      INTEGER NOT NULL,    -- 1.. within the verse
        kind      TEXT NOT NULL,       -- 'lemma' | 'addition' (no Hebrew lemma) | 'signs' (list at a chapter's end)
        field_ref TEXT NOT NULL,       -- the verse as Field numbers it
        hebrew    TEXT NOT NULL,       -- the lemma as printed, or ''
        latin     TEXT NOT NULL,       -- Field's Latin translation of it, or ''
        first_word INTEGER,            -- the lemma's words in the verse, from 0, counted in the
        last_word  INTEGER,            -- Westminster Leningrad Codex
        printed   TEXT NOT NULL        -- the readings as one text, as printed; ^n is a footnote mark
    );
    CREATE INDEX entry_verse ON entry(verse, rank);
    CREATE TABLE entry_page (entry INTEGER NOT NULL, place INTEGER NOT NULL, volume INTEGER NOT NULL,
        page TEXT NOT NULL, leaf TEXT NOT NULL, PRIMARY KEY (entry, place)) WITHOUT ROWID;
    CREATE TABLE reading (
        id         INTEGER PRIMARY KEY,
        key        TEXT NOT NULL UNIQUE, -- 'GEN.1.3.1.2'
        entry      INTEGER NOT NULL,
        place      INTEGER NOT NULL,   -- 1.. within the entry
        translator TEXT NOT NULL,      -- translator.id
        label      TEXT NOT NULL,      -- the name as printed
        named      TEXT NOT NULL,      -- translator.id of the printed name, where translator is 'uncertain'
        together   TEXT NOT NULL,      -- all names printed for this one text, 'Ἀ. Σ. Θ.', or ''
        kind       TEXT NOT NULL,      -- 'column' | 'variant' (in brackets inside another) | 'supplied' (※ words
                                       -- of the Septuagint, from this translator) | 'lead' (before any name)
        inside     INTEGER,            -- the reading it stands in
        sign       TEXT NOT NULL,      -- '※' or '÷' of a supplied reading
        aliter     INTEGER NOT NULL,   -- 1: after 'Aliter', another form of the reading before
        bracketed  INTEGER NOT NULL,   -- 1: Field puts the whole reading in square brackets
        edition    TEXT NOT NULL,      -- 'juxta ed. 2dam', or ''
        text       TEXT NOT NULL,
        status     TEXT NOT NULL       -- 'unchecked' | 'verified' on the scan | 'isolated': looked up, not settled
    );
    CREATE INDEX reading_entry ON reading(entry, place);
    CREATE INDEX reading_translator ON reading(translator);
    CREATE TABLE note (                -- a footnote; id is 'volume.leaf.section.number'
        id TEXT PRIMARY KEY, latin TEXT NOT NULL, english TEXT NOT NULL) WITHOUT ROWID;
    CREATE TABLE reading_note (reading INTEGER NOT NULL, place INTEGER NOT NULL, note TEXT NOT NULL,
        PRIMARY KEY (reading, place)) WITHOUT ROWID;
    CREATE TABLE loose_note (note TEXT PRIMARY KEY, book INTEGER NOT NULL) WITHOUT ROWID; -- no mark in the text leads to it
"""


def volume(usfm):
    return 2 if usfm in VOLUME_2 else 1


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_json(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=1) + "\n"


# ---------------------------------------------------------------- the pinned source

def digests(root):
    """What the import reads, by SHA-256: each data file, and one digest for each folder of page files."""
    root, out = Path(root), {}
    for name in ["LICENSE.md"] + ["data/%s.json" % b[4] for b in field_source.BOOKS]:
        if (root / name).exists():
            out[name] = sha256((root / name).read_bytes())
    for folder in ("transcription", "footnotes-en"):
        lines = "".join("%s  %s\n" % (sha256(p.read_bytes()), p.relative_to(root).as_posix())
                        for p in sorted((root / folder).rglob("*.txt")))
        out[folder + "/"] = sha256(lines.encode())
    return out


def check_source(root, source):
    found = digests(root)
    wrong = sorted(k for k in set(found) | set(source["files"]) if found.get(k) != source["files"].get(k))
    if wrong:
        raise SystemExit("not the pinned source (%s): %s. Check its license and contents, then update sources.json"
                         % (source["commit"], ", ".join(wrong[:5])))


def chapter_lengths():
    out = defaultdict(dict)
    for line in (HERE / "verses.tsv").read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            book, chapter, count = map(int, line.split("\t"))
            out[book][chapter] = count
    return out


# ---------------------------------------------------------------- entries and readings

class Compiler:
    def __init__(self, root, placements, corrections, checks):
        self.root, self.placements, self.corrections = root, placements, corrections
        self.checks = {c["id"]: c for c in checks}
        if len(self.checks) != len(checks):
            raise SystemExit("checks.json checks a reading twice")
        self.entries, self.notes, self.loose = [], {}, []
        self.report = {"moved_to_the_right_lemma": [], "corrected": [], "decided_places": [], "marks_without_a_note": []}
        self.lengths = chapter_lengths()

    def book(self, book):
        number, usfm, _, _, file = book
        entries, loose, moved = field_source.read_book(self.root, file)
        self.correct(usfm, entries)
        decisions = self.placements.get(usfm, {})
        unknown = set(decisions) - {e["key"] for e in entries}
        if unknown:
            raise SystemExit("placements.json: %s has no entry %s" % (usfm, sorted(unknown)[0]))
        field_source.place(entries, usfm == "PSA", self.lengths[number], decisions)
        self.report["moved_to_the_right_lemma"] += [dict(m, book=usfm) for m in moved]
        self.report["decided_places"] += [{"book": usfm, "entry": k, **v} for k, v in decisions.items()]
        order = sorted(range(len(entries)), key=lambda i: (
            entries[i]["verse"] is None, entries[i]["verse"] or (0, 0), entries[i]["order"], i))
        rank = Counter()
        for i in order:
            e = entries[i]
            rank[e["verse"]] += 1
            self.entry(book, e, rank[e["verse"]])
        for key, latin, english in loose:
            key = "%d.%s" % (volume(usfm), key)
            self.note(key, latin, english)
            self.loose.append((key, number))

    def correct(self, usfm, entries):
        """Put back what the scan shows where the transcription slipped."""
        wanted = {k: v for k, v in self.corrections.items() if k.startswith(usfm + " ")}
        for e in entries:
            for c in wanted.pop("%s %s" % (usfm, e["key"]), ()):
                parts = [p for p in e["parts"] if p["leaf"] == c["leaf"] and p["text"].count(c["from"]) == 1]
                if len(parts) != 1:
                    raise SystemExit("corrections.json: %s %s no longer reads %r" % (usfm, e["key"], c["from"]))
                parts[0]["text"] = parts[0]["text"].replace(c["from"], c["to"])
                self.report["corrected"].append({"entry": "%s %s" % (usfm, e["key"]), **c})
        if wanted:
            raise SystemExit("corrections.json: no entry %s" % sorted(wanted)[0])

    def note(self, key, latin, english):
        if self.notes.setdefault(key, (latin, english)) != (latin, english):
            raise SystemExit("two footnotes are called " + key)

    def entry(self, book, e, rank):
        number, usfm, _, _, _ = book
        chapter, verse = e["verse"] or (None, None)
        key = "%s.%d.%d.%d" % (usfm, chapter, verse, rank) if e["verse"] else "%s.unplaced.%d" % (usfm, rank)
        text, printed, marks = "", "", []
        for part in e["parts"]:
            marked, numbers = attribution.mark_notes(part["text"], len(marks))
            text, printed = field_source.join(text, marked), field_source.join(printed, part["text"])
            for n in numbers:
                note = part["notes"].get(n)
                marks.append(note and "%d.%s" % (volume(usfm), note[0]))
                if note:
                    self.note(marks[-1], *note[1:])
                else:
                    self.report["marks_without_a_note"].append({"entry": key, "leaf": part["leaf"], "mark": n})
        out = {"key": key, "book": number, "usfm": usfm, "verse": e["verse"], "rank": rank, "kind": e["kind"],
               "field_ref": e["header"] or ("%d:%d" % e["field"] if e["field"] else ""), "hebrew": e["hebrew"], "latin": e["latin"],
               "words": e["words"] if e["how"] == "lemma" else None, "printed": printed, "how": e["how"],
               "source": e["key"], "missing": e["missing"],
               "pages": [(volume(usfm), p["page"], p["leaf"]) for p in e["parts"]],
               "readings": []}
        places = {}
        for at, row in enumerate(attribution.split(text)):
            if row["kind"] == "lead" and at == 0 and re.fullmatch(r"_[^Α-ωἀ-῾]*", row["text"]) and not row["marks"]:
                out["latin"] = field_source.join(out["latin"], row["text"])  # the end of the Latin, after a page break
                continue
            names = row["names"] or [{"translator": "unlabeled", "label": "", "doubt": False, "edition": ""}]
            labels = " ".join(dict.fromkeys(n["label"] for n in names))
            for n in names:
                place = len(out["readings"]) + 1
                places.setdefault(at, place)
                reading = {"key": "%s.%d" % (key, place), "place": place,
                           "translator": "uncertain" if n["doubt"] else n["translator"],
                           "named": n["translator"] if n["doubt"] else "", "label": bare(n["label"]),
                           "together": bare(labels) if len(names) > 1 else "", "kind": row["kind"],
                           "inside": places.get(row["inside"]), "sign": row["sign"], "aliter": int(row["aliter"]),
                           "bracketed": int(row["bracketed"]), "edition": n["edition"], "text": row["text"],
                           "notes": [marks[m] for m in dict.fromkeys(row["marks"]) if marks[m]], "status": "unchecked"}
                self.check(reading)
                out["readings"].append(reading)
        self.entries.append(out)

    def check(self, reading):
        c = self.checks.pop(reading["key"], None)
        if c:
            if (c["translator"], c["text"]) != (reading["translator"], reading["text"]):
                raise SystemExit("checks.json: %s has changed since it was checked: %s %s"
                                 % (reading["key"], reading["translator"], reading["text"]))
            reading["status"] = {"match": "verified", "corrected": "verified", "unresolved": "isolated"}[c["result"]]

    def finish(self):
        if self.checks:
            raise SystemExit("checks.json: no reading " + sorted(self.checks)[0])
        readings = [r for e in self.entries for r in e["readings"]]
        per_book = defaultdict(Counter)
        for e in self.entries:
            for r in e["readings"]:
                per_book[e["usfm"]][r["translator"]] += 1
        self.report = {
            "entries": len(self.entries), "entries_with_a_verse": sum(e["verse"] is not None for e in self.entries),
            "entries_missing_from_the_source_data": sum(e["missing"] for e in self.entries),
            "verses": len({(e["book"], e["verse"]) for e in self.entries if e["verse"]}),
            "readings": len(readings), "translators": dict(Counter(r["translator"] for r in readings).most_common()),
            "kinds": dict(Counter(r["kind"] for r in readings).most_common()),
            "status": dict(Counter(r["status"] for r in readings).most_common()),
            "places": dict(Counter(e["how"] for e in self.entries).most_common()),
            "notes": len(self.notes), "notes_without_english": sum(not n[1] for n in self.notes.values()),
            "loose_notes": len(self.loose),
            "unmapped": [{"entry": e["key"], "field_ref": e["field_ref"], "leaf": e["pages"][0][2],
                          "readings": len(e["readings"]), "printed": e["printed"][:80]}
                         for e in self.entries if e["verse"] is None],
            "entries_without_readings": [e["key"] for e in self.entries if not e["readings"]],
            "books": {b: dict(c.most_common()) for b, c in per_book.items()}, **self.report}


def bare(text):
    return re.sub("[\uE000-\uF8FF]", "", text)


# ---------------------------------------------------------------- this repository's pack

def write_sqlite(path, work, source):
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO meta VALUES (?,?)", sorted({
        "id": NAME, "title": TITLE, "schema": "1", "license": LICENSE,
        "license_url": "https://creativecommons.org/licenses/by/4.0/", "source": source["name"],
        "source_url": source["url"], "source_version": source["commit"], "credit": source["credit"],
        "verse": "book * 1000000 + chapter * 1000 + verse", "numbering": "Hebrew, as in Miqra",
        "changes": "Readings divided by translator; entries continued over a page joined to the right lemma; entries "
                   "missing from the structured files restored from the page files; verses of entries without a lemma "
                   "renumbered as Hebrew ones; slips found on the scans corrected; the Greek morphology left out",
    }.items()))
    con.executemany("INSERT INTO book VALUES (?,?,?,?)", [b[:4] for b in field_source.BOOKS])
    con.executemany("INSERT INTO translator VALUES (?,?,?)", [(k, *v) for k, v in sorted(TRANSLATORS.items())])
    con.executemany("INSERT INTO note VALUES (?,?,?)", [(k, *v) for k, v in sorted(work.notes.items())])
    con.executemany("INSERT INTO loose_note VALUES (?,?)", sorted(work.loose))
    reading_id = 0
    for i, e in enumerate(work.entries, 1):
        verse = e["book"] * 1_000_000 + e["verse"][0] * 1000 + e["verse"][1] if e["verse"] else None
        con.execute("INSERT INTO entry VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
            i, e["key"], e["book"], verse, e["rank"], e["kind"], e["field_ref"], e["hebrew"], e["latin"],
            *(e["words"] or (None, None)), e["printed"]))
        con.executemany("INSERT INTO entry_page VALUES (?,?,?,?,?)", [(i, n, *p) for n, p in enumerate(e["pages"], 1)])
        first = reading_id
        for r in e["readings"]:
            reading_id += 1
            con.execute("INSERT INTO reading VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                reading_id, r["key"], i, r["place"], r["translator"], r["label"], r["named"], r["together"], r["kind"],
                first + r["inside"] if r["inside"] else None, r["sign"], r["aliter"], r["bracketed"], r["edition"],
                r["text"], r["status"]))
            con.executemany("INSERT INTO reading_note VALUES (?,?,?)", [(reading_id, n, k) for n, k in enumerate(r["notes"], 1)])
    con.commit()
    con.execute("VACUUM")
    con.close()


def write_pack(out, work, source, release):
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        write_sqlite(Path(tmp) / "pack", work, source)
        raw = (Path(tmp) / "pack").read_bytes()
    packed = lzma.compress(raw, preset=9 | lzma.PRESET_EXTREME)
    file = NAME + ".sqlite.xz"
    (out / file).write_bytes(packed)
    row = dict(zip(COLUMNS, [NAME, TITLE, file, file, sha256(packed), len(packed), sha256(raw), len(raw), LICENSE]))
    table = io.StringIO()
    writer = csv.DictWriter(table, COLUMNS, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, quotechar=None)
    writer.writeheader()
    writer.writerow(row)
    manifest = table.getvalue().encode()
    (out / "manifest.tsv").write_bytes(manifest)
    (out / "manifest.json").write_text(json.dumps({"version": 1, "release": release, "packs": [row]}, indent=2) + "\n", encoding="utf-8")
    notices(out)
    (out / "channels").mkdir()
    (out / "channels" / (NAME + ".json")).write_text(json.dumps({
        "schema": 1, "channel": NAME, "release": release, "base_url": "%s/%s-v%d" % (RELEASES, NAME, release),
        "manifest": "manifest.tsv", "manifest_size": len(manifest), "manifest_sha256": sha256(manifest)}, indent=2) + "\n", encoding="utf-8")


def notices(out):
    for name in ("ATTRIBUTION.md", "LICENSES.txt"):
        shutil.copyfile(HERE / "release" / name, out / name)


# ---------------------------------------------------------------- the exchange pack for Miqra

def remarks(e, r):
    """What a reader must know about a row beyond its text, in this dataset's own words."""
    out = []
    if r["translator"] == "uncertain":
        out.append("Attribution uncertain. Field prints: %s" % (r["together"] or r["label"]))
    elif r["together"]:
        out.append("One text for several names. Field prints: %s" % r["together"])
    elif r["translator"] == "unlabeled":
        out.append("Field gives no name for these words")
    if r["kind"] == "variant":
        out.append("Printed in brackets inside another reading")
    if r["kind"] == "supplied":
        out.append("Words of the Septuagint column marked %s, which Field gives to this source" % r["sign"])
    if r["aliter"]:
        out.append("Aliter: another form of the reading before it")
    if r["bracketed"]:
        out.append("Field puts this reading in square brackets")
    if r["edition"]:
        out.append("Field: %s" % r["edition"])
    if attribution.VACAT.fullmatch(r["text"]):
        out.append("Vacat: there is no translation here")
    if re.search(r"\d\s*[–,-]\s*\d", e["field_ref"]):
        out.append("Field prints this for %s together" % e["field_ref"])
    return ["[Dataset note: %s.]" % x.rstrip(".") for x in out]


def source_ref(e):
    pages = "; ".join("vol. %s, p. %s (scan %s, leaf %s)" % ("I" * v, p or "?", SCANS[v], leaf) for v, p, leaf in e["pages"])
    return ("Field 1875, %s, at %s %s" % (pages, e["usfm"], e["field_ref"])).strip()


def exchange_rows(work):
    for e in work.entries:
        chapter, verse = e["verse"] or (None, None)
        for r in e["readings"]:
            notes = remarks(e, r)
            for key in r["notes"]:
                latin, english = work.notes[key]
                notes.append("[%s] %s" % (key.rsplit(".", 1)[1], english or latin))
            yield r["status"], {
                "id": r["key"], "book": e["usfm"], "chapter": chapter, "verse": verse, "translator": r["translator"],
                "text": r["text"], "note": "\n".join(notes) or None, "source_ref": source_ref(e),
                "verified": r["status"] == "verified"}


def exchange_entries(work):
    for e in work.entries:
        chapter, verse = e["verse"] or (None, None)
        yield {"id": e["key"], "book": e["usfm"], "chapter": chapter, "verse": verse, "field_ref": e["field_ref"],
               "hebrew": e["hebrew"] or None, "latin": e["latin"] or None, "printed": e["printed"], "source_ref": source_ref(e)}


def matches(value, schema, root=None):
    """Whether a value fits the parts of JSON Schema that schema.json uses."""
    root = root or schema
    if "$ref" in schema:
        return matches(value, root["$defs"][schema["$ref"].rsplit("/", 1)[1]], root)
    kinds = {"string": str, "integer": int, "boolean": bool, "null": type(None), "object": dict}
    wanted = schema.get("type")
    if wanted and not any(type(value) is kinds[k] for k in ([wanted] if isinstance(wanted, str) else wanted)):
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if isinstance(value, str) and ("pattern" in schema and not re.search(schema["pattern"], value) or len(value) < schema.get("minLength", 0)):
        return False
    if isinstance(value, int) and value < schema.get("minimum", value):
        return False
    if isinstance(value, dict) and "properties" in schema:
        return set(schema["required"]) <= set(value) <= set(schema["properties"]) and all(
            matches(v, schema["properties"][k], root) for k, v in value.items())
    return True


def write_exchange(out, work, source):
    out.mkdir(parents=True)
    schema = read_json("schema.json")
    files = {"hexapla.jsonl": [], "unmapped.jsonl": [], "isolated.jsonl": [], "entries.jsonl": []}
    for status, row in exchange_rows(work):
        kind = "reading" if row["verse"] else "unmapped_reading"
        if not matches(row, schema["$defs"][kind], schema):
            raise SystemExit("a row does not fit schema.json: %s" % row)
        files["isolated.jsonl" if status == "isolated" else "hexapla.jsonl" if row["verse"] else "unmapped.jsonl"].append(row)
    for row in exchange_entries(work):
        if not matches(row, schema["$defs"]["entry"], schema):
            raise SystemExit("an entry does not fit schema.json: %s" % row)
        files["entries.jsonl"].append(row)
    listed = []
    for name, rows in files.items():
        data = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows).encode()
        (out / name).write_bytes(data)
        listed.append({"name": name, "rows": len(rows), "size": len(data), "sha256": sha256(data)})
    notices(out)
    shutil.copyfile(HERE / "schema.json", out / "schema.json")
    for name in ("schema.json", "ATTRIBUTION.md", "LICENSES.txt"):
        data = (out / name).read_bytes()
        listed.append({"name": name, "size": len(data), "sha256": sha256(data)})
    (out / "manifest.json").write_text(dump({
        "schema_version": 1, "id": "field-hexapla", "title": TITLE, "language": "grc", "license": "CC-BY-4.0",
        "attribution": source["credit"], "source_urls": [source["url"], *("https://archive.org/details/" + s for s in SCANS.values())],
        "source_commit": source["commit"], "numbering": "Hebrew, as in Miqra", "files": listed}), encoding="utf-8")


# ---------------------------------------------------------------- the whole

def inside_git(path):
    path = path.resolve()
    return any((p / ".git").exists() for p in [path, *path.parents])


def build(root, out, release=1, source=None, placements=None, corrections=None, checks=None, books=None):
    """Compile into `out`, which must not exist yet. Tests pass their own small source and tables."""
    source = source or read_json("sources.json")
    check_source(root, source)
    if out.exists():
        raise SystemExit("%s exists; name a new folder" % out)
    work = Compiler(root, read_json("placements.json") if placements is None else placements,
                    read_json("corrections.json") if corrections is None else corrections,
                    read_json("checks.json")["checks"] if checks is None else checks)
    for book in field_source.BOOKS:
        if books is None or book[1] in books:
            work.book(book)
    work.finish()
    write_pack(out / ("%s-v%d" % (NAME, release)), work, source, release)
    write_exchange(out / "field-hexapla", work, source)
    (out / "report.json").write_text(dump(work.report), encoding="utf-8")
    for p in out.rglob("*"):
        if p.is_file() and p.stat().st_size >= MAX_FILE_SIZE:
            raise SystemExit("%s is 50 MB or larger" % p)
    return work


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--release", type=int, default=1)
    given = p.parse_args()
    if inside_git(given.out):
        raise SystemExit("--out is inside a git checkout; compiled data does not belong in git")
    work = build(given.source, given.out, given.release)
    print(json.dumps({k: len(v) if isinstance(v, list) else v for k, v in work.report.items() if k != "books"}, ensure_ascii=False, indent=1))
    for path in sorted(q for q in given.out.rglob("*") if q.is_file()):
        print("%10d  %s  %s" % (path.stat().st_size, sha256(path.read_bytes()), path.relative_to(given.out)))
    # The gate of integrity/README.md: nothing lost, hidden, relabeled or changed.
    sys.path.append(str(HERE.parent.parent / "integrity"))
    from check import compiled
    compiled(given.out / ("%s-v%d" % (NAME, given.release)), "hexapla")


if __name__ == "__main__":
    main()
