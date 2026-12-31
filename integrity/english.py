"""Data integrity reader and independent source derivation for the public English Bible packs (bsb, kjv).

Registered via integrity/registry.json ("modules": ["english_gate"]) so the shared files
gate.py, check.py, and readers.py stay identical to Miqra's repository.
"""
import csv
import io
import json
import re
import zipfile
from pathlib import Path

import gate
import readers
from gate import exact, words
from readers import at

TANAKH = ("GEN EXO LEV NUM DEU JOS JDG 1SA 2SA 1KI 2KI ISA JER EZK HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL "
          "PSA PRO JOB SNG RUT LAM ECC EST DAN EZR NEH 1CH 2CH").split()
ENGLISH_TANAKH = ("GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SNG ISA JER LAM EZK DAN "
                  "HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL").split()
NEW = "MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV".split()
BOOK_ID = {**{c: i for i, c in enumerate(TANAKH)}, **{c: 100 + i for i, c in enumerate(NEW)}}
ORDER = ENGLISH_TANAKH + NEW
LANGUAGES = {"Hebrew": "hbo", "Aramaic": "arc", "Greek": "grc"}
RELATIONS = {"same", "renumbered", "split", "joined", "split+joined", "absent"}
BASES = {"words", "number", "read"}
LINK_HOW = {"same", "spelling", "joined", "pair"}
WORD_TAG = re.compile(r"\\(\+?)w ([^\\|]*)\|[^\\]*\\\1w\*")
USFM_TOK = re.compile(r"\\(\+?)([a-z]+\d?)(\*?)")
HEADING_MARKERS = {"ms", "s1", "s2", "r", "qa"}
LINE_MARKERS = {"p", "lf", "pc", "q1", "q2", "qr", "li1", "li2", "d"}
SPAN_MARKERS = {"add", "nd", "wj", "tl", "fv", "fqa"}
BOOK_META = {"id", "ide", "h", "toc1", "toc2", "toc3", "mt1", "mt2"}
SKIP_MARKERS = {"mt1", "mt2", "s1", "s2", "ms", "r", "qa"}


def vid(code, chapter, verse):
    return BOOK_ID[code] * 1_000_000 + chapter * 1000 + verse


@readers.reader("english")
def english_pack(t):
    """Reads a compiled English Bible SQLite pack (bsb or kjv) into integrity records."""
    for r in t("SELECT * FROM source"):
        yield ("source", r["file"], {"license": r["license"]}, True,
               {k: exact(r[k]) for k in ("title", "url", "retrieved", "sha256", "credit", "used_for")})
    for r in t("SELECT * FROM meta"):
        stream = "meta-digest" if r["key"] in ("tanakh_text_sha256", "greek_text_sha256") else "meta"
        yield stream, r["key"], {}, True, {"value": exact(r["value"])}
    books = {}
    for r in t("SELECT * FROM book"):
        books[r["id"]] = r["code"]
        yield "book", r["code"], {"place": str(r["place"])}, True, {"id": str(r["id"]), "name": exact(r["name"]), "title": exact(r["title"])}
    usfm_by_book = {code: [] for code in books.values()}
    for r in t("SELECT book, usfm FROM piece ORDER BY id"):
        usfm_by_book[books[r["book"]]].append(r["usfm"])
    for code, parts in sorted(usfm_by_book.items()):
        yield "usfm", code, {}, True, {"usfm": exact("".join(parts))}
    verses = {}
    for r in t("SELECT id, text FROM verse"):
        verses[r["id"]] = r["text"]
        yield "verse", at(r["id"]), {}, True, {"text": exact(r["text"])}
    h_seq = {}
    for r in t("SELECT verse, marker, text FROM heading ORDER BY id"):
        v = r["verse"]
        n = h_seq[v] = h_seq.get(v, 0) + 1
        yield "heading", f"{at(v)}.{n}", {"marker": r["marker"]}, True, {"text": exact(r["text"])}
    n_seq = {}
    for r in t("SELECT verse, ref, text, usfm FROM note ORDER BY id"):
        v = r["verse"]
        n = n_seq[v] = n_seq.get(v, 0) + 1
        yield "note", f"{at(v)}.{n}", {"ref": r["ref"]}, True, {"text": exact(r["text"]), "usfm": exact(r["usfm"])}
    l_seq = {}
    for r in t("SELECT verse, marker FROM line ORDER BY verse, start, n"):
        v = r["verse"]
        n = l_seq[v] = l_seq.get(v, 0) + 1
        yield "line", f"{at(v)}.{n}", {"marker": r["marker"]}, True, {}
    s_seq = {}
    for r in t("SELECT verse, start, end, kind FROM span ORDER BY verse, start, end, kind"):
        v = r["verse"]
        n = s_seq[v] = s_seq.get(v, 0) + 1
        yield "span", f"{at(v)}.{n}", {"kind": r["kind"]}, True, {"words": words(verses[v][r["start"]:r["end"]])}
    for r in t("SELECT * FROM map ORDER BY verse, n"):
        yield ("map", f"{at(r['verse'])}.{r['n']}",
               {"relation": r["relation"], "basis": r["basis"], "title": str(r["title"])}, True,
               {"miqra": at(r["miqra"]) if r["miqra"] is not None else "",
                "start": str(r["start"]) if r["start"] is not None else "",
                "end": str(r["end"]) if r["end"] is not None else ""})
    if "word" in t.names():
        forms = {r["id"]: r for r in t("SELECT * FROM form")}
        parsings = {r["id"]: r for r in t("SELECT * FROM parsing")}
        w_ref = {}
        for r in t("SELECT * FROM word ORDER BY id"):
            ref = f"{at(r['verse'])}.{r['shown']}"
            w_ref[r["id"]] = ref
            f, p = forms[r["form"]], parsings[r["parsing"]]
            yield ("word", ref, {"language": r["language"], "strong": str(r["strong"] or "")}, True,
                   {"word": exact(f["word"]), "marked": exact(f["marked"]), "translit": exact(f["translit"]),
                    "short": exact(p["short"]), "long": exact(p["long"]), "english": exact(r["english"])})
            yield ("word-span", ref, {}, True,
                   {"start": "" if r["start"] is None else str(r["start"]),
                    "end": "" if r["end"] is None else str(r["end"])})
        for r in t("SELECT * FROM link"):
            yield "link", f"{at(r['miqra'])}.{r['place']}.{r['part']}>{w_ref[r['word']]}", {"how": r["how"]}, True, {}


# -- Independent USFM & source parsing for derive.py ---------------------------------------

def _norm_ws(s):
    return re.sub(r"[ \t\n]+", " ", s).strip()


def _parse_inline(content, collect_notes=True):
    """Independent inline USFM scanner: returns (plain_text, spans, notes).
    spans: [(start, end, kind)], notes: [(ref, text, raw_usfm)]."""
    out, open_spans, spans, notes = [], {}, [], []
    i, n = 0, len(content)
    while i < n:
        m = USFM_TOK.search(content, i)
        if not m:
            out.append(content[i:])
            break
        out.append(content[i:m.start()])
        _, name, close = m.groups()
        i = m.end()
        if not close and i < n and content[i] in " \n":
            i += 1
        if name in ("f", "x") and not close:
            end_tag = f"\\{name}*"
            end_at = content.find(end_tag, i)
            raw = content[m.start():end_at + len(end_tag)]
            inner = content[i:end_at]
            i = end_at + len(end_tag)
            if collect_notes:
                notes.append(_parse_note(inner, raw))
        elif name in SPAN_MARKERS:
            pos = sum(len(x) for x in out)
            if close:
                spans.append((open_spans.pop(name), pos, name))
            else:
                open_spans[name] = pos
        elif name == "ref" and not close:
            end_at = content.find("\\ref*", i)
            ref_body = content[i:end_at]
            out.append(ref_body.split("|", 1)[0])
            i = end_at + 5
        elif name in ("rq", "qs") and not close:
            end_at = content.find(f"\\{name}*", i)
            i = end_at + len(name) + 2
        elif name == "b" and not close:
            out.append(" ")
    raw_text = "".join(out)
    # Collapse whitespace and remap span offsets
    cleaned, at_pos = [], []
    for ch in raw_text:
        at_pos.append(len(cleaned))
        if ch in " \t\n":
            if cleaned and cleaned[-1] != " ":
                cleaned.append(" ")
        else:
            cleaned.append(ch)
    at_pos.append(len(cleaned))
    if cleaned and cleaned[-1] == " ":
        cleaned.pop()
    text = "".join(cleaned)
    end_len = len(text)
    final_spans = []
    for a, b, kind in sorted(spans):
        a, b = min(at_pos[a], end_len), min(at_pos[b], end_len)
        while a < b and text[a] == " ":
            a += 1
        while b > a and text[b - 1] == " ":
            b -= 1
        if a < b:
            final_spans.append((a, b, kind))
    return text, sorted(final_spans), notes


def _parse_note(inner, raw):
    """Extract (ref, plain_text, raw_usfm) from the inside of a \\f ... \\f* or \\x ... \\x*."""
    # Strip caller at start (+, -, etc.)
    s = inner.lstrip()
    if s and s[0] in "+-*":
        s = s[1:].lstrip()
    ref = ""
    parts = []
    i = 0
    cur_tag = None
    while i < len(s):
        m = USFM_TOK.search(s, i)
        if not m:
            seg = s[i:]
            if cur_tag in ("fr", "xo"):
                ref += seg
            else:
                parts.append(seg)
            break
        seg = s[i:m.start()]
        if cur_tag in ("fr", "xo"):
            ref += seg
        else:
            parts.append(seg)
        _, name, close = m.groups()
        i = m.end()
        if not close and i < len(s) and s[i] in " \n":
            i += 1
        if name == "ref" and not close:
            end_at = s.find("\\ref*", i)
            parts.append(s[i:end_at].split("|", 1)[0])
            i = end_at + 5
        elif not close:
            cur_tag = name
        else:
            cur_tag = None
    return _norm_ws(ref), _norm_ws("".join(parts)), raw


def _scan_usfm_book(raw_text):
    """Independent USFM book scanner returning dict of code, names, verses, headings, lines, spans, notes."""
    cuts = sorted({
        0,
        *(m.start() for m in re.finditer(r"^\\[a-z]+\d?", raw_text, re.M)),
        *(m.start() for m in re.finditer(r"\\v \d", raw_text)),
        len(raw_text),
    })
    code, names = None, {}
    chapter, verse = 0, 0
    verses = {}       # (c, v) -> [raw_chunks]
    raw_headings = [] # (c, v, has_text_after_in_verse, marker, text)
    v_lines = {}      # (c, v) -> [marker]
    waiting = []
    after_ms = False
    cur_has_text = False

    def flush_waiting(c, v):
        if waiting:
            v_lines.setdefault((c, v), []).extend(waiting)
            waiting.clear()

    for a, b in zip(cuts, cuts[1:]):
        piece = raw_text[a:b]
        m = re.match(r"\\([a-z]+\d?)", piece)
        marker, content = m.group(1), piece[m.end():]
        if marker == "id":
            code = content.split()[0]
        elif marker in BOOK_META:
            names[marker] = _parse_inline(content[1:], collect_notes=False)[0]
        elif marker == "c":
            chapter, verse, waiting, cur_has_text = int(content), 0, [], False
        elif marker == "b":
            waiting.append("b")
        elif marker in HEADING_MARKERS or (marker == "d" and after_ms):
            txt, _, _ = _parse_inline(content[1:], collect_notes=False)
            raw_headings.append([chapter, verse, marker, txt, None])
        elif marker in LINE_MARKERS:
            waiting.append(marker)
            if content.strip():
                if verse == 0:
                    flush_waiting(chapter, 1)
                    verses.setdefault((chapter, 1), []).append(content[1:])
                    for h in raw_headings:
                        if h[0] == chapter and h[1] == 0 and h[4] is None:
                            h[4] = (chapter, 1)
                else:
                    flush_waiting(chapter, verse)
                    verses.setdefault((chapter, verse), []).append(" " + content[1:])
                    for h in raw_headings:
                        if h[0] == chapter and h[1] == verse and h[4] is None:
                            h[4] = (chapter, verse)
        elif marker == "v":
            vm = re.match(r" (\d+) ?", content)
            num = int(vm.group(1))
            verse = num
            flush_waiting(chapter, verse)
            tail = content[vm.end():]
            if (chapter, verse) in verses and tail:
                verses[(chapter, verse)].append(" " + tail)
            else:
                verses.setdefault((chapter, verse), []).append(tail)
            for h in raw_headings:
                if h[4] is None:
                    h[4] = (chapter, verse)
        if marker != "b":
            after_ms = (marker == "ms")

    out_verses, out_spans, out_notes = {}, {}, {}
    for (c, v), chunks in sorted(verses.items()):
        text, spans, notes = _parse_inline("".join(chunks))
        out_verses[(c, v)] = text
        if spans:
            out_spans[(c, v)] = spans
        if notes:
            out_notes[(c, v)] = notes

    order = sorted(out_verses)
    last_v = order[-1]
    headings = []
    for c, v, marker, txt, target in raw_headings:
        tc, tv = target if target is not None else last_v
        headings.append((tc, tv, marker, txt))
    return {
        "code": code,
        "names": names,
        "verses": out_verses,
        "lines": v_lines,
        "headings": headings,
        "spans": out_spans,
        "notes": out_notes,
    }


def _zip_usfms(zip_path):
    with zipfile.ZipFile(zip_path) as z:
        names = sorted(n for n in z.namelist() if n.lower().endswith(".usfm"))
        return [z.read(n).decode("utf-8-sig") for n in names]


def _derive_english(name, sources_dir, root, derive_module):
    Expected = derive_module.Expected
    sources = json.loads((Path(root) / "tools/english/sources.json").read_text(encoding="utf-8"))[name]
    e = Expected()

    for f in sources["files"]:
        e.add("source", f["file"], {"license": f["license"]}, True,
              {k: exact(f[k]) for k in ("title", "url", "retrieved", "sha256", "credit", "used_for")})

    meta = {
        "id": name, "schema": "1", "title": sources["title"], "abbreviation": sources["abbreviation"],
        "language": "en", "edition": sources["edition"], "license": sources["license"],
        "text_license": sources["text_license"], "credit": sources["credit"], "changes": sources["changes"],
        "verse": "book * 1000000 + chapter * 1000 + verse", "places": "Unicode code points, from 0",
        **sources.get("meta", {}),
    }
    for k, v in meta.items():
        e.add("meta", k, {}, True, {"value": exact(v)})
    e.compute("meta-digest", lambda found: [
        f"{r[1]}: not a 64-hex sha256" for r in found
        if not re.fullmatch(r"[0-9a-f]{64}", r[4].get("value", ""))
    ])

    usfm_zip = Path(sources_dir) / ("bsb_usfm.zip" if name == "bsb" else "eng-kjv2006_usfm.zip")
    raw_books = _zip_usfms(usfm_zip)
    parsed_books = []
    for raw in raw_books:
        code = re.match(r"\\id (\w+)", raw).group(1)
        if name == "kjv":
            stripped = WORD_TAG.sub(lambda m: m.group(2), raw)
            e.change("kjv-strongs-tags",
                     ("usfm", code, {}, True, {"usfm": exact(raw)}),
                     ("usfm", code, {}, True, {"usfm": exact(stripped)}))
            parsed_books.append((code, raw, _scan_usfm_book(stripped)))
        else:
            e.add("usfm", code, {}, True, {"usfm": exact(raw)})
            parsed_books.append((code, raw, _scan_usfm_book(raw)))

    parsed_books.sort(key=lambda item: ORDER.index(item[0]))
    book_names = {}
    for place, (code, _, info) in enumerate(parsed_books, 1):
        book_names[info["names"]["h"]] = code
        e.add("book", code, {"place": str(place)}, True,
              {"id": str(BOOK_ID[code]), "name": exact(info["names"]["h"]), "title": exact(info["names"]["mt1"])})

    # Verses
    if name == "bsb":
        verse_texts = {}
        lines = (Path(sources_dir) / "bsb.txt").read_text(encoding="utf-8-sig").splitlines()[3:]
        for row in lines:
            if not row.strip():
                continue
            where, _, txt = row.partition("\t")
            m = re.fullmatch(r"(.+) (\d+):(\d+)", where)
            v_id = vid(book_names[m.group(1)], int(m.group(2)), int(m.group(3)))
            verse_texts[v_id] = txt.strip()
            e.add("verse", at(v_id), {}, True, {"text": exact(txt.strip())})
    else:
        verse_texts = {}
        for code, _, info in parsed_books:
            for (c, v), txt in sorted(info["verses"].items()):
                v_id = vid(code, c, v)
                verse_texts[v_id] = txt
                e.add("verse", at(v_id), {}, True, {"text": exact(txt)})

    # Headings, notes, lines, spans from USFM
    h_seq, n_seq, l_seq, s_seq = {}, {}, {}, {}
    for code, _, info in parsed_books:
        for c, v, marker, txt in info["headings"]:
            v_id = vid(code, c, v)
            n = h_seq[v_id] = h_seq.get(v_id, 0) + 1
            e.add("heading", f"{at(v_id)}.{n}", {"marker": marker}, True, {"text": exact(txt)})
        for (c, v), notes in sorted(info["notes"].items()):
            v_id = vid(code, c, v)
            for ref, txt, raw_n in notes:
                n = n_seq[v_id] = n_seq.get(v_id, 0) + 1
                e.add("note", f"{at(v_id)}.{n}", {"ref": ref}, True, {"text": exact(txt), "usfm": exact(raw_n)})
        for (c, v), markers in sorted(info["lines"].items()):
            v_id = vid(code, c, v)
            for marker in markers:
                n = l_seq[v_id] = l_seq.get(v_id, 0) + 1
                e.add("line", f"{at(v_id)}.{n}", {"marker": marker}, True, {})
        for (c, v), spans in sorted(info["spans"].items()):
            v_id = vid(code, c, v)
            txt = info["verses"][(c, v)]
            for a, b, kind in spans:
                n = s_seq[v_id] = s_seq.get(v_id, 0) + 1
                e.add("span", f"{at(v_id)}.{n}", {"kind": kind}, True, {"words": words(txt[a:b])})

    # Computed map (cross-checked against verse keys and kjv-verses.tsv)
    kjv_read = set()
    if name == "kjv":
        for line in (Path(root) / "tools/english/kjv-verses.tsv").read_text(encoding="utf-8").splitlines()[1:]:
            if line.strip() and not line.startswith("#"):
                kjv_read.add(line.split("\t")[0].strip())

    def proof_map(found):
        errs = []
        seen_verses = set()
        for _, ident, labels, _, texts in found:
            v_ref = ident.rsplit(".", 1)[0]
            seen_verses.add(v_ref)
            if labels.get("relation") not in RELATIONS:
                errs.append(f"{ident}: bad relation {labels.get('relation')!r}")
            if labels.get("basis") not in BASES:
                errs.append(f"{ident}: bad basis {labels.get('basis')!r}")
            if texts.get("start") and texts.get("end"):
                b_s, c_s, v_s = map(int, v_ref.split(":"))
                v_len = len(verse_texts[b_s * 1_000_000 + c_s * 1000 + v_s])
                s_i, e_i = int(texts["start"]), int(texts["end"])
                if not (0 <= s_i <= e_i <= v_len):
                    errs.append(f"{ident}: span {s_i}..{e_i} out of 0..{v_len}")
        if len(seen_verses) != len(verse_texts):
            errs.append(f"mapped {len(seen_verses)} verses, expected {len(verse_texts)}")
        return errs

    e.compute("map", proof_map)

    if name == "bsb":
        rows = csv.reader(io.StringIO((Path(sources_dir) / "bsb_tables.tsv").read_text(encoding="utf-8-sig"), newline=""),
                          delimiter="\t", quoting=csv.QUOTE_NONE)
        next(rows)
        cur_v, by_verse = None, {}
        for r in rows:
            if r[12].strip():
                m = re.fullmatch(r"(.+) (\d+):(\d+)", r[12].strip())
                cur_v = vid(book_names[m.group(1)], int(m.group(2)), int(m.group(3)))
            if r[5].strip() or r[18].strip():
                by_verse.setdefault(cur_v, []).append(r)
        word_has_source = set()
        for v_id, there in by_verse.items():
            there.sort(key=lambda r: float(r[2]))
            for shown, r in enumerate(there, 1):
                lang = LANGUAGES[r[4]]
                word_s, marked_s, translit_s, short_s, long_s = (r[i].strip() for i in (5, 6, 7, 8, 9))
                num = re.match(r"\d+", (r[11] if lang == "grc" else r[10]).strip())
                strong = str(int(num.group())) if num else ""
                ref = f"{at(v_id)}.{shown}"
                if word_s:
                    word_has_source.add(ref)
                e.add("word", ref, {"language": lang, "strong": strong}, True,
                      {"word": exact(word_s), "marked": exact("" if marked_s == word_s else marked_s),
                       "translit": exact(translit_s), "short": exact(short_s), "long": exact(long_s),
                       "english": exact(r[18].strip())})

        def proof_word_span(found):
            errs = []
            for _, ident, _, _, texts in found:
                if texts["start"] or texts["end"]:
                    b_s, c_s, v_s = map(int, ident.split(".")[:3][0].split(":"))
                    v_len = len(verse_texts[b_s * 1_000_000 + c_s * 1000 + v_s])
                    s_i, e_i = int(texts["start"]), int(texts["end"])
                    if not (0 <= s_i <= e_i <= v_len):
                        errs.append(f"{ident}: word-span {s_i}..{e_i} out of 0..{v_len}")
            return errs

        def proof_link(found):
            errs = []
            for _, ident, labels, _, _ in found:
                if labels.get("how") not in LINK_HOW:
                    errs.append(f"{ident}: bad how {labels.get('how')!r}")
                w_ref = ident.split(">", 1)[1]
                if w_ref not in word_has_source:
                    errs.append(f"{ident}: links to word without source word")
            return errs

        e.compute("word-span", proof_word_span)
        e.compute("link", proof_link)

    return {name: e}


def register_derivers(derive_module):
    derive_module.derives("bsb")(lambda sources_dir, root: _derive_english("bsb", sources_dir, root, derive_module))
    derive_module.derives("kjv")(lambda sources_dir, root: _derive_english("kjv", sources_dir, root, derive_module))
