#!/usr/bin/env python3
"""Compile the Berean Standard Bible and the King James Version into one SQLite pack each. See docs/ENGLISH.md.

  compile_english.py --bsb FOLDER --kjv FOLDER --tanakh FILE --greek FILE --hebrew-nt FILE --out FOLDER [--only bsb]

FOLDER holds the files named in sources.json, as downloaded. No network is used, and two runs give the same bytes.
"""
import argparse
import collections
import csv
import difflib
import hashlib
import io
import json
import lzma
import re
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import align  # noqa: E402
import usfm  # noqa: E402
import verses as vs  # noqa: E402

RELEASES = "https://github.com/mmccray/open-antiquity/releases/download"
COLUMNS = "id title file url sha256 size unpacked_sha256 unpacked license".split()
PRESET = 9 | lzma.PRESET_EXTREME
MAX_FILE_SIZE = 50 * 1000 * 1000
MAX_UNPACKED = 64 * 1024 * 1024  # an app refuses more
SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE source (            -- every file the pack was made from
    file TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL, retrieved TEXT NOT NULL, sha256 TEXT NOT NULL,
    license TEXT NOT NULL, credit TEXT NOT NULL, used_for TEXT NOT NULL);
CREATE TABLE book (              -- place: its place in the translation
    id INTEGER PRIMARY KEY, code TEXT NOT NULL, place INTEGER NOT NULL, name TEXT NOT NULL, title TEXT NOT NULL);
CREATE TABLE verse (             -- the words of a verse, by the translation's own numbers; '' where it prints none
    id INTEGER PRIMARY KEY, text TEXT NOT NULL);
CREATE TABLE line (              -- a paragraph or a line of poetry begins here; marker: p, q1, q2, li1, d (a psalm's title), b (a blank line) ...
    verse INTEGER NOT NULL, start INTEGER NOT NULL, n INTEGER NOT NULL, marker TEXT NOT NULL, PRIMARY KEY (verse, start, n)) WITHOUT ROWID;
CREATE TABLE span (              -- words marked in the source: add (added by the translators), nd (the divine name), wj (words of Jesus) ...
    verse INTEGER NOT NULL, start INTEGER NOT NULL, end INTEGER NOT NULL, kind TEXT NOT NULL,
    PRIMARY KEY (verse, start, end, kind)) WITHOUT ROWID;
CREATE TABLE heading (           -- stands before the character `start` of the verse, or after its last one
    id INTEGER PRIMARY KEY, verse INTEGER NOT NULL, start INTEGER NOT NULL, marker TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE note (              -- stands after `start` characters of the verse, or of the heading if there is one
    id INTEGER PRIMARY KEY, verse INTEGER NOT NULL, heading INTEGER, start INTEGER NOT NULL, ref TEXT NOT NULL, text TEXT NOT NULL,
    usfm TEXT NOT NULL);
CREATE TABLE piece (             -- the source file itself: all the pieces of a book, end to end
    id INTEGER PRIMARY KEY, book INTEGER NOT NULL, chapter INTEGER NOT NULL, verse INTEGER NOT NULL, marker TEXT NOT NULL,
    usfm TEXT NOT NULL);
CREATE TABLE map (               -- the verses of Miqra that an English verse is, in the order of the English; every English verse is here
    verse INTEGER NOT NULL, n INTEGER NOT NULL,
    miqra INTEGER,               -- NULL: Miqra has no such verse
    start INTEGER, end INTEGER,  -- the part of the English that is this verse; NULL where two are mixed
    title INTEGER NOT NULL,      -- 1: this part is a psalm's title
    relation TEXT NOT NULL,      -- same, renumbered, split, joined, split+joined, absent
    basis TEXT NOT NULL,         -- words: the source words were found there; number: only the number; read: by reading both
    PRIMARY KEY (verse, n)) WITHOUT ROWID;
CREATE INDEX map_miqra ON map(miqra);
CREATE INDEX note_verse ON note(verse);
CREATE INDEX heading_verse ON heading(verse);
"""
WORDS = """
CREATE TABLE form (id INTEGER PRIMARY KEY, word TEXT NOT NULL, marked TEXT NOT NULL, translit TEXT NOT NULL);  -- marked: with the signs of the Greek editions, '' if the same
CREATE TABLE parsing (id INTEGER PRIMARY KEY, short TEXT NOT NULL, long TEXT NOT NULL);
CREATE TABLE word (              -- a Hebrew, Aramaic or Greek word behind the English, as the tables have it
    id INTEGER PRIMARY KEY,      -- in the order of the source
    verse INTEGER NOT NULL,      -- English numbers
    shown INTEGER NOT NULL,      -- its place in the order of the English, from 1
    language TEXT NOT NULL,      -- hbo, arc, grc
    form INTEGER NOT NULL, parsing INTEGER NOT NULL, strong INTEGER,
    english TEXT NOT NULL,       -- as the tables have it: [added], {words}, - not translated, . . . and vvv: with another word
    start INTEGER, end INTEGER); -- that English in the verse
CREATE TABLE link (              -- the word in Miqra: verse, place in its text split at spaces, part of that split at maqafs, from 0
    miqra INTEGER NOT NULL, place INTEGER NOT NULL, part INTEGER NOT NULL, word INTEGER NOT NULL,
    how TEXT NOT NULL,           -- same letters; spelling; joined: one word there and two here, or the reverse; pair: the other of a word written one way and read another
    PRIMARY KEY (miqra, place, part, word)) WITHOUT ROWID;
CREATE INDEX word_verse ON word(verse);
"""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_json(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def pinned(folder, files):
    """The source files, or a refusal: another file under the same name is another edition."""
    out = {}
    for f in files:
        data = (Path(folder) / f["file"]).read_bytes()
        if sha256(data) != f["sha256"]:
            raise SystemExit("%s is not the file pinned in sources.json" % f["file"])
        out[f["file"]] = data
    return out


def usfm_books(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = sorted(n for n in z.namelist() if n.lower().endswith(".usfm"))
        return [z.read(n).decode("utf-8-sig") for n in names]


# ---------------------------------------------------------------- the texts

class Text:
    """One translation: its words by verse, and what stands at places in them."""

    def __init__(self, books):
        self.books = sorted(books, key=lambda b: ORDER.index(b.code))
        self.words = {}
        self.lines, self.spans, self.notes, self.titles = {}, {}, {}, {}
        for b in self.books:
            for (c, v), line in sorted(b.verses.items()):
                k = vs.key(b.code, c, v)
                self.words[k], self.lines[k], self.spans[k], self.notes[k] = line.text, line.lines, line.spans, line.notes
        self.respelled = {}
        self.find_titles()

    def find_titles(self):
        self.titles = {}
        for k, lines in self.lines.items():
            if k // 1000000 == vs.BOOKS["PSA"] and k % 1000 == 1 and lines and lines[0][1] == "d":
                rest = [a for a, m in lines[1:] if a > 0]
                self.titles[k] = min(rest) if rest else len(self.words[k])

    def reword(self, plain):
        """Take the words from the publisher's plain text, and carry every place over to them."""
        if set(self.words) - set(plain) or any(t for k, t in plain.items() if k not in self.words):
            raise SystemExit("the plain text and the USFM do not have the same verses")
        for k, text in plain.items():
            old = self.words.get(k)
            if old is None:
                self.words[k], self.lines[k], self.spans[k], self.notes[k] = "", [], [], []
                continue
            if old != text:
                if letters(old) != letters(text):
                    raise SystemExit("%s has other words in the plain text" % vs.ref(k))
                self.respelled[k] = (old, text)
                move = carrier(old, text)
                self.lines[k] = [(move(a, True), m) for a, m in self.lines[k]]
                self.spans[k] = [(move(a, True), move(b, False), n) for a, b, n in self.spans[k]]
                self.notes[k] = [(move(a, False), *rest) for a, *rest in self.notes[k]]
                for b in self.books:
                    b.headings = [(p, c, v, move(a, True) if a and vs.key(b.code, c, v) == k else a, *rest)
                                  for p, c, v, a, *rest in b.headings]
                self.words[k] = text
        self.find_titles()


ORDER = ("GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SNG ISA JER LAM EZK DAN HOS JOL AMO "
         "OBA JON MIC NAM HAB ZEP HAG ZEC MAL " + vs.NEW_TESTAMENT).split()


def letters(s):
    return re.sub(r"[\W_]", "", s)


def carrier(old, new):
    """A place in `old` -> the same place in `new`, which has the same words but other signs and blanks."""
    here, there = [i for i, c in enumerate(old) if not c.isspace()], [i for i, c in enumerate(new) if not c.isspace()]
    a, b = "".join(old[i] for i in here), "".join(new[i] for i in there)
    at = {}
    for x, y, n in difflib.SequenceMatcher(None, a, b, False).get_matching_blocks():
        for d in range(n):
            at[x + d] = y + d

    def move(place, begins):
        if begins:  # the sign that follows, or the next one that both have
            n = sum(i < place for i in here)
            while n < len(here) and n not in at:
                n += 1
            return there[at[n]] if n < len(here) else len(new)
        n = sum(i < place for i in here) - 1
        while n >= 0 and n not in at:
            n -= 1
        return there[at[n]] + 1 if n >= 0 else 0
    return move


def bsb_plain(data, names):
    """bsb.txt: "Genesis 1:1 TAB words", after three lines of its own."""
    out = {}
    head, rows = data.decode("utf-8-sig").splitlines()[:3], data.decode("utf-8-sig").splitlines()[3:]
    if head[2] != "Verse\tBerean Standard Bible":
        raise SystemExit("bsb.txt does not begin as it should")
    for row in rows:
        if not row.strip():
            continue
        where, _, text = row.partition("\t")
        m = re.fullmatch(r"(.+) (\d+):(\d+)", where)
        k = vs.key(names[m.group(1)], int(m.group(2)), int(m.group(3)))
        if k in out:
            raise SystemExit("%s is twice in bsb.txt" % where)
        out[k] = text.strip()
    return out


VPL_CODES = {"SOL": "SNG", "EZE": "EZK", "JOE": "JOL", "NAH": "NAM", "JOH": "JHN", "MAR": "MRK", "PHI": "PHP", "JAM": "JAS",
             "1JO": "1JN", "2JO": "2JN", "3JO": "3JN"}


def check_kjv(text, data):
    """eBible's own plain text of the same edition, which has [ ] around added words: the same signs in every verse."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        name = next(n for n in z.namelist() if n.endswith("_vpl.txt"))
        rows = z.read(name).decode("utf-8-sig").splitlines()
    seen = {}
    for row in rows:
        m = re.fullmatch(r"(\w{3}) (\d+):(\d+) (.*)", row)
        code = VPL_CODES.get(m.group(1), m.group(1))
        seen[vs.key(code, int(m.group(2)), int(m.group(3)))] = m.group(4)

    def bare(s):
        return re.sub(r"\s+", "", re.sub(r"[\[\]]", "", s))
    if set(seen) != set(text.words) or any(bare(seen[k]) != bare(t) for k, t in text.words.items()):
        raise SystemExit("eBible's plain text and USFM differ")


# ---------------------------------------------------------------- Miqra's verses

class Miqra:
    """The texts the numbers and places are of: {verse: words}."""

    def __init__(self, tanakh, greek, hebrew_nt):
        self.tanakh, self.greek = self.read(tanakh, 1), self.read(greek, 0)
        self.numbers = set(self.tanakh) | set(self.greek) | set(self.read(hebrew_nt, 0))

    @staticmethod
    def read(path, first):
        con = sqlite3.connect("file:%s?mode=ro&immutable=1" % Path(path).resolve(), uri=True)
        try:
            rows = con.execute("SELECT book_id, chapter, verse_num, text FROM verses ORDER BY book_id, chapter, verse_num").fetchall()
        finally:
            con.close()
        return {(b - first) * 1000000 + c * 1000 + v: t for b, c, v, t in rows}

    @staticmethod
    def digest(text):
        return sha256("".join("%d\t%s\n" % x for x in sorted(text.items())).encode())


# ---------------------------------------------------------------- the BSB's words

class Word:
    __slots__ = "verse order shown language word marked translit short long strong english span links".split()


LANGUAGES = {"Hebrew": "hbo", "Aramaic": "arc", "Greek": "grc"}


def table_words(data, names, text):
    """The rows of bsb_tables.tsv that have a word, in the order of the source; and what the check of the English found."""
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), delimiter="\t", quoting=csv.QUOTE_NONE)
    head = [h.strip() for h in next(rows)]
    if head[:5] != ["Heb Sort", "Greek Sort", "BSB Sort", "Verse", "Language"] or head[18] != "BSB version" or len(head) != 23:
        raise SystemExit("bsb_tables.tsv does not have the columns it should")
    verse, by_verse, seen = None, collections.OrderedDict(), set()
    for r in rows:
        if r[12].strip():
            m = re.fullmatch(r"(.+) (\d+):(\d+)", r[12].strip())
            verse = vs.key(names[m.group(1)], int(m.group(2)), int(m.group(3)))
            if verse in seen:
                raise SystemExit("%s is twice in the tables" % r[12])
            seen.add(verse)
        if r[5].strip() or r[18].strip():
            by_verse.setdefault(verse, []).append(r)
    if seen != set(text.words):
        raise SystemExit("the tables and the text do not have the same verses")
    out, report = [], {"cells_without_a_place": [], "english_without_a_cell": []}
    for verse, there in by_verse.items():
        there.sort(key=lambda r: float(r[2]))
        spans, left = align.spans(text.words[verse], [r[18] for r in there])
        if left:
            report["english_without_a_cell"].append([vs.ref(verse), left])
        for n, (r, span) in enumerate(zip(there, spans), 1):
            if span is None and align.said(r[18]).strip(" ,.;:?!()“”‘’—"):
                report["cells_without_a_place"].append([vs.ref(verse), r[18].strip()])
            w = Word()
            w.verse, w.shown, w.language, w.span, w.links = verse, n, LANGUAGES[r[4]], span, []
            w.order = float(r[1] if w.language == "grc" else r[0])
            w.word, w.marked, w.translit, w.short, w.long = (r[i].strip() for i in (5, 6, 7, 8, 9))
            number = re.match(r"\d+", (r[11] if w.language == "grc" else r[10]).strip())
            w.strong, w.english = int(number.group()) if number else None, r[18].strip()
            out.append(w)
    out.sort(key=lambda w: (w.verse // 1000000, w.order, w.shown))
    return out, report


def tie(words, miqra):
    """Give every word its places in Miqra's text; the links of a verse that is not there are taken back."""
    by_book = collections.defaultdict(list)
    for w in words:
        if w.word:
            by_book[w.verse // 1000000].append(w)
    for book, here in sorted(by_book.items()):
        greek = book >= 100
        text = miqra.greek if greek else miqra.tanakh
        split, bare = (align.greek_words, align.greek_letters) if greek else (align.hebrew_words, align.hebrew_letters)
        there = [(k, *w) for k in sorted(text) if k // 1000000 == book for w in split(text[k])]
        pairs = align.join([bare(w.word) for w in here], [t[3] for t in there])
        for i, j, how in put_home(pairs, [bare(w.word) for w in here], [w.verse for w in here], [t[0] for t in there]):
            here[i].links.append((there[j][0], there[j][1], there[j][2], how))
        if not greek:
            pair_up(here, text)
        by_verse = collections.defaultdict(list)
        for w in here:
            by_verse[w.verse].append(w)
        for ws in by_verse.values():
            if sum(bool(w.links) for w in ws) * 2 < len(ws):
                for w in ws:
                    w.links = []


def put_home(pairs, letters_of, verse_of, miqra_of):
    """A small word that one text lacks can be joined to its like in the next verse, and leave the one there without a
    partner. Such a link goes to the word whose verse it is, if that is free, has the same letters and keeps the order."""
    counts, tied = collections.defaultdict(collections.Counter), collections.defaultdict(list)
    for i, j, _ in pairs:
        counts[verse_of[i]][miqra_of[j]] += 1
        tied[i].append(j)
    size = collections.Counter(verse_of)
    usual = {v: c.most_common(1)[0][0] for v, c in counts.items() if sum(c.values()) * 2 >= size[v]}
    out = []
    for i, j, how in pairs:
        if how == align.SAME and usual.get(verse_of[i]) != miqra_of[j] and counts[verse_of[i]][miqra_of[j]] <= 2:
            for step in (1, -1):
                k = i + step
                while 0 <= k < len(letters_of) and k not in tied and letters_of[k] != letters_of[i]:
                    k += step
                if 0 <= k < len(letters_of) and k not in tied and usual.get(verse_of[k]) == miqra_of[j]:
                    tied[k] = tied.pop(i)
                    i = k
                    break
        out.append((i, j, how))
    return out


def pair_up(here, text):
    """Where Miqra prints a word as written and as read, the tables have one of them, or both: the other has its links too."""
    at = collections.defaultdict(list)
    for w in here:
        for k, place, part, _ in w.links:
            at[(k, place, part)].append(w)
    for k in sorted({k for k, _, _ in at}):
        if "(" not in text[k]:
            continue
        for sides in align.written_and_read(text[k]):
            tied = [[at[(k, *x)] for x in side] for side in sides]
            for full, empty, places in ((tied[0], tied[1], sides[1]), (tied[1], tied[0], sides[0])):
                if any(empty) or not any(full):
                    continue
                if len(full) == len(places):
                    groups = full
                else:
                    groups = [list(dict.fromkeys(w for ws in full for w in ws))] * len(places)
                for ws, (place, part) in zip(groups, places):
                    for w in ws:
                        w.links.append((k, place, part, "pair"))
                break


# ---------------------------------------------------------------- the maps

def by_number(k, text, miqra):
    """A verse without words to go by: its own number, if a New Testament of Miqra has it, or if the Tanakh keeps its
    place with a dash, as in Joshua 21."""
    known = k in miqra.numbers if k // 1000000 >= 100 else miqra.tanakh.get(k) == "\u2014"
    return [vs.Part(k, 0, len(text), "number") if known else vs.Part(None, 0, len(text), "words")]


def bsb_map(text, words, miqra):
    here = collections.defaultdict(list)
    for w in words:
        if w.word:
            for m in dict.fromkeys(x[0] for x in w.links):
                here[w.verse].append((m, w.span))
            if not w.links:
                here[w.verse].append((None, w.span))
    return {k: vs.from_words(t, here[k]) or by_number(k, t, miqra) for k, t in text.words.items()}


def kjv_map(text, bsb, bsb_titles, bsb_words, read, miqra):
    """The BSB's, where that needs no place inside a verse, or only the end of a psalm's title. All else must have been read."""
    out, unread = {}, []
    for k, t in text.words.items():
        there = bsb.get(k)
        if k in read:
            out[k] = vs.from_reading(t, read[k])
        elif there is None:
            raise SystemExit("%s: only one of the two has it" % vs.ref(k))
        elif len(there) == 1:
            out[k] = [vs.Part(there[0].miqra, 0, len(t), "number" if there[0].basis == "number" else "words")] if there[0].miqra else by_number(k, t, miqra)
        elif len(there) == 2 and k in text.titles and there[1].start == bsb_titles.get(k) and 0 < text.titles[k] < len(t):
            cut = text.titles[k]
            out[k] = [vs.Part(there[0].miqra, 0, cut, "words"), vs.Part(there[1].miqra, cut, len(t), "words")]
        else:
            unread.append(k)
    if unread:
        raise SystemExit("to be read and entered in kjv-verses.tsv:\n" + "\n".join(
            "%s\t%s\n    %s" % (vs.ref(k), "\t".join(vs.ref(p.miqra) for p in bsb[k]), text.words[k]) for k in unread))
    return out


def unreached(parts, miqra):
    """Miqra's verses that no English verse is said to be. In the New Testament the Greek is the measure."""
    seen = {p.miqra for ps in parts.values() for p in ps}
    return [vs.ref(k) for k in sorted((set(miqra.tanakh) | set(miqra.greek)) - seen)]


# ---------------------------------------------------------------- the pack

def write_sqlite(path, name, source, text, parts, words, miqra):
    con = sqlite3.connect(path)
    con.execute("PRAGMA page_size=4096")
    con.executescript(SCHEMA)
    meta = {
        "id": name, "schema": "1", "title": source["title"], "abbreviation": source["abbreviation"], "language": "en",
        "edition": source["edition"], "license": source["license"], "text_license": source["text_license"],
        "credit": source["credit"], "changes": source["changes"], "verse": "book * 1000000 + chapter * 1000 + verse",
        "places": "Unicode code points, from 0", "tanakh_text_sha256": miqra.digest(miqra.tanakh),
        "greek_text_sha256": miqra.digest(miqra.greek), **source.get("meta", {})}
    con.executemany("INSERT INTO meta VALUES (?,?)", sorted(meta.items()))
    con.executemany("INSERT INTO source VALUES (?,?,?,?,?,?,?,?)", [
        tuple(f[k] for k in ("file", "title", "url", "retrieved", "sha256", "license", "credit", "used_for")) for f in source["files"]])
    piece = head = note = 0
    for place, b in enumerate(text.books, 1):
        book = vs.BOOKS[b.code]
        con.execute("INSERT INTO book VALUES (?,?,?,?,?)", (book, b.code, place, b.names["h"], b.names["mt1"]))
        for c, v, marker, raw in b.pieces:
            piece += 1
            con.execute("INSERT INTO piece VALUES (?,?,?,?,?,?)", (piece, book, c, v, marker, raw))
        for _, c, v, at, marker, said, notes in b.headings:
            head += 1
            k = vs.key(b.code, c, v)
            con.execute("INSERT INTO heading VALUES (?,?,?,?,?)", (head, k, at, marker, said))
            for a, _, where, body, raw in notes:
                note += 1
                con.execute("INSERT INTO note VALUES (?,?,?,?,?,?,?)", (note, k, head, a, where, body, raw))
    for k in sorted(text.words):
        con.execute("INSERT INTO verse VALUES (?,?)", (k, text.words[k]))
        con.executemany("INSERT INTO line VALUES (?,?,?,?)", [(k, a, n, m) for n, (a, m) in enumerate(text.lines[k], 1)])
        con.executemany("INSERT INTO span VALUES (?,?,?,?)", [(k, *s) for s in sorted(set(text.spans[k]))])
        for a, _, where, body, raw in text.notes[k]:
            note += 1
            con.execute("INSERT INTO note VALUES (?,?,?,?,?,?,?)", (note, k, None, a, where, body, raw))
    how = vs.relations(parts)
    for k in sorted(parts):
        title = text.titles.get(k, 0)
        con.executemany("INSERT INTO map VALUES (?,?,?,?,?,?,?,?)", [
            (k, n, p.miqra, p.start, p.end, int(p.end is not None and 0 < p.end <= title), how[k], p.basis) for n, p in enumerate(parts[k], 1)])
    if words:
        con.executescript(WORDS)
        forms, parsings = {}, {}
        for i, w in enumerate(words, 1):
            form = (w.word, "" if w.marked == w.word else w.marked, w.translit)
            f, p = forms.setdefault(form, len(forms) + 1), parsings.setdefault((w.short, w.long), len(parsings) + 1)
            con.execute("INSERT INTO word VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (i, w.verse, w.shown, w.language, f, p, w.strong, w.english, *(w.span or (None, None))))
            con.executemany("INSERT INTO link VALUES (?,?,?,?,?)", [(k, place, part, i, h) for k, place, part, h in w.links])
        con.executemany("INSERT INTO form VALUES (?,?,?,?)", [(i, *f) for f, i in forms.items()])
        con.executemany("INSERT INTO parsing VALUES (?,?,?)", [(i, *p) for p, i in parsings.items()])
    con.commit()
    con.execute("VACUUM")
    con.close()


def prove(path, books, text):
    """Read back what was written: every file whole, and every verse as it was."""
    con = sqlite3.connect("file:%s?mode=ro&immutable=1" % path, uri=True)
    try:
        for raw in books:
            book = vs.BOOKS[re.match(r"\\id (\w+)", raw).group(1)]
            if "".join(x for x, in con.execute("SELECT usfm FROM piece WHERE book = ? ORDER BY id", (book,))) != raw:
                raise SystemExit("a book does not read back as it was")
        if dict(con.execute("SELECT id, text FROM verse")) != text.words:
            raise SystemExit("a verse does not read back as it was")
    finally:
        con.close()


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def write_release(out, name, source, books, text, parts, words, miqra, release):
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pack"
        write_sqlite(path, name, source, text, parts, words, miqra)
        prove(path, books, text)
        raw = path.read_bytes()
    packed = lzma.compress(raw, preset=PRESET)
    if len(packed) >= MAX_FILE_SIZE or len(raw) > MAX_UNPACKED:
        raise SystemExit("%s is too large: %d, unpacked %d" % (name, len(packed), len(raw)))
    file = name + ".sqlite.xz"
    (out / file).write_bytes(packed)
    row = dict(zip(COLUMNS, [name, source["title"], file, file, sha256(packed), len(packed), sha256(raw), len(raw), source["license"]]))
    table = "\t".join(COLUMNS) + "\n" + "\t".join(str(row[c]) for c in COLUMNS) + "\n"
    (out / "manifest.tsv").write_bytes(table.encode())
    (out / "manifest.json").write_text(dump({"version": 1, "release": release, "packs": [row]}), encoding="utf-8")
    for notice in ("ATTRIBUTION.md", "LICENSES.txt"):
        shutil.copyfile(HERE / "release" / name / notice, out / notice)
    return {"schema": 1, "channel": name, "release": release, "base_url": "%s/%s-v%d" % (RELEASES, name, release),
            "manifest": "manifest.tsv", "manifest_size": len(table.encode()), "manifest_sha256": sha256(table.encode())}


def differences(maps):
    """The table for people, a copy of which is beside this file: every verse that is not simply the verse of the same number."""
    out = ["translation\tverse\tmiqra\trelation\tbasis\n"]
    for name, parts in maps.items():
        how = vs.relations(parts)
        for k in sorted(parts):
            if how[k] != "same" or parts[k][0].basis != "words":
                there = " + ".join(vs.ref(p.miqra) + ("" if p.start is None else "" if len(parts[k]) == 1 else " from %d" % p.start)
                                   if p.miqra is not None else "none" for p in parts[k])
                out.append("%s\t%s\t%s\t%s\t%s\n" % (name, vs.ref(k), there, how[k], parts[k][0].basis))
    return "".join(out)


def facts(text, parts, miqra):
    how = vs.relations(parts)
    markers = collections.Counter(h[4] for b in text.books for h in b.headings)
    return {"books": len(text.books), "verses": len(text.words), "verses_without_words": [vs.ref(k) for k, t in sorted(text.words.items()) if not t],
            "headings": dict(sorted(markers.items())), "notes": sum(map(len, text.notes.values())) + sum(len(h[6]) for b in text.books for h in b.headings),
            "spans": dict(sorted(collections.Counter(s[2] for x in text.spans.values() for s in x).items())), "psalm_titles": len(text.titles),
            "relations": dict(sorted(collections.Counter(how.values()).items())),
            "absent": [vs.ref(k) for k in sorted(how) if how[k] == "absent"],
            "by_number_only": [vs.ref(k) for k in sorted(parts) if parts[k][0].basis == "number"],
            "mixed": [vs.ref(k) for k in sorted(parts) if parts[k][0].start is None],
            "miqra_verses_without_english": unreached(parts, miqra)}


def load_bsb(files):
    books = usfm_books(files["bsb_usfm.zip"])
    text = Text([usfm.parse(b) for b in books])
    names = {b.names["h"]: b.code for b in text.books}
    text.reword(bsb_plain(files["bsb.txt"], names))
    return books, text, names


def load_kjv(files):
    books = [usfm.without_word_tags(b) for b in usfm_books(files["eng-kjv2006_usfm.zip"])]
    text = Text([usfm.parse(b) for b in books])
    check_kjv(text, files["eng-kjv2006_vpl.zip"])
    return books, text


def build(bsb, kjv, miqra, out, sources=None, read=None, release=1, only=None):
    """Compile into `out`, which must not exist yet. The BSB is always read: its words say which verse is which."""
    sources = sources or read_json("sources.json")
    if out.exists():
        raise SystemExit("%s exists; name a new folder" % out)
    out.mkdir(parents=True)
    report, maps, pointers = {}, {}, {}
    files = pinned(bsb, sources["bsb"]["files"])
    books, text, names = load_bsb(files)
    words, found = table_words(files["bsb_tables.tsv"], names, text)
    tie(words, miqra)
    parts = maps["bsb"] = bsb_map(text, words, miqra)
    vs.check(text.words, parts)
    if only != "kjv":
        pointers["bsb"] = write_release(out / ("bsb-v%d" % release), "bsb", sources["bsb"], books, text, parts, words, miqra, release)
        how = collections.Counter(h for w in words for *_, h in w.links)
        reached = {x[:3] for w in words for x in w.links}
        there = {(k, w, p) for t, split in ((miqra.tanakh, align.hebrew_words), (miqra.greek, align.greek_words))
                 for k, v in t.items() for w, p, _ in split(v)}
        report["bsb"] = {**facts(text, parts, miqra), **found, "words": len(words), "links": dict(sorted(how.items())),
                         "source_words_without_a_link": [[vs.ref(w.verse), w.word, w.english] for w in words if w.word and not w.links],
                         "miqra_words_without_a_link": [[vs.ref(k), w, p] for k, w, p in sorted(there - reached)],
                         "signs_differ_between_usfm_and_plain_text": [[vs.ref(k), *x] for k, x in sorted(text.respelled.items())]}
    if only != "bsb":
        kbooks, ktext = load_kjv(pinned(kjv, sources["kjv"]["files"]))
        read = vs.read_table((HERE / "kjv-verses.tsv").read_text(encoding="utf-8")) if read is None else read
        kparts = maps["kjv"] = kjv_map(ktext, parts, text.titles, words, read, miqra)
        vs.check(ktext.words, kparts)
        pointers["kjv"] = write_release(out / ("kjv-v%d" % release), "kjv", sources["kjv"], kbooks, ktext, kparts, None, miqra, release)
        report["kjv"] = facts(ktext, kparts, miqra)
    (out / "pointers").mkdir()
    for name, p in pointers.items():
        (out / "pointers" / (name + ".json")).write_text(dump(p), encoding="utf-8")
    (out / "english-verses.tsv").write_text(differences(maps), encoding="utf-8")
    (out / "report.json").write_text(dump(report), encoding="utf-8")
    return report


def inside_git(path):
    return any((p / ".git").exists() for p in [path.resolve(), *path.resolve().parents])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--bsb", "--kjv", "--tanakh", "--greek", "--hebrew-nt", "--out"):
        p.add_argument(name, type=Path, required=name != "--kjv")
    p.add_argument("--only", choices=("bsb", "kjv"))
    p.add_argument("--release", type=int, default=1)
    a = p.parse_args()
    if inside_git(a.out):
        raise SystemExit("--out is inside a git checkout; compiled data does not belong in git")
    if a.only != "bsb" and not a.kjv:
        raise SystemExit("--kjv is needed")
    report = build(a.bsb, a.kjv, Miqra(a.tanakh, a.greek, a.hebrew_nt), a.out, release=a.release, only=a.only)
    print(json.dumps({n: {k: len(v) if isinstance(v, list) else v for k, v in r.items()} for n, r in report.items()}, ensure_ascii=False, indent=1))
    for f in sorted(q for q in a.out.rglob("*") if q.is_file()):
        print("%10d  %s  %s" % (f.stat().st_size, sha256(f.read_bytes()), f.relative_to(a.out)))
    # The gate of integrity/README.md: nothing lost, hidden, relabeled or changed.
    sys.path.insert(0, str(HERE.parent.parent / "integrity"))
    from check import compiled  # noqa: E402
    if a.only != "kjv":
        compiled(a.out / ("bsb-v%d" % a.release), "bsb")
    if a.only != "bsb":
        compiled(a.out / ("kjv-v%d" % a.release), "kjv")


if __name__ == "__main__":
    main()
