#!/usr/bin/env python3
"""Compile Philo's Greek works from First1KGreek into a data pack. See docs/PHILO.md.

  fetch   download the pinned source files and check them (network)
  build   write the pack and the Miqra exchange pack (no network)
  verify  compare a built pack with the source XML (no network)
  lock    record the checksums of a First1KGreek checkout in sources/philo.json (maintainers)
"""
import argparse
import collections
import json
import re
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oalib as oa  # noqa: E402
import philo_quotes  # noqa: E402
import scripture_refs as refs  # noqa: E402
from tei_flow import Flow, TEI, XML, UnknownElement, name_of, plain  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "sources/philo.json"
LICENSE = "CC BY-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
NATIVE, EXCHANGE = "philo", "philo-miqra-exchange"
LINE_ENTRY = re.compile(r"\s*(?:sqq?\.+|ss?\.)?,?\s*(?:cf\.\s*)?$")
LINE_NUMBER = re.compile(r"(?<![\w,.])(\d{1,2})(?:\s*[-\u2013\u2014]\s*(\d{1,2}))?(?![\w,])")
MISREAD = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1"})


class PhiloError(ValueError):
    pass


def find(element, path):
    return element.find("/".join(TEI + p for p in path.split("/")))


def find_all(element, tag):
    return element.iter(TEI + tag)


# ---------------------------------------------------------------- header

def license_problem(header):
    """None if every license in the header is CC BY-SA 4.0, else what is wrong."""
    found = list(find_all(header, "licence")) + list(find_all(header, "license"))
    if not found:
        return "no license"
    for e in found:
        target = (e.get("target") or "").strip().replace("http://", "https://").rstrip("/") + "/"
        words = plain(e)
        if target != LICENSE_URL or not re.search(r"Attribution-ShareAlike 4\.0", words):
            return "license is %r (%s)" % (words, target)
    return None


def read_header(header):
    """Titles, people, printed edition and corrections, in the source's own words."""
    title = find(header, "fileDesc/titleStmt")
    credits = []
    for e in title:
        name = name_of(e)
        if name == "respStmt":
            people = [plain(p) for p in e if name_of(p) in ("persName", "name", "orgName")]
            credits.append({"names": people, "roles": [plain(r) for r in find_all(e, "resp")]})
        elif name in ("editor", "funder", "principal", "sponsor"):
            credits.append({"names": [plain(e)], "roles": [name]})
    printed = []
    for m in find_all(find(header, "fileDesc/sourceDesc"), "monogr"):
        def words(tag):
            return [plain(e) for e in find_all(m, tag) if plain(e)]
        printed.append({
            "title": "; ".join(words("title")), "editors": words("editor"), "publisher": "; ".join(words("publisher")),
            "place": "; ".join(words("pubPlace")), "date": "; ".join(words("date")),
            "volume": "; ".join(plain(e) for e in find_all(m, "biblScope") if e.get("unit") == "volume")})
    scans = [e.get("target") for e in find_all(find(header, "fileDesc/sourceDesc"), "ref") if e.get("target")]
    changes = [{"who": e.get("who"), "when": e.get("when"), "text": plain(e)}
               for e in find_all(header, "change") if plain(e)]
    publication = find(header, "fileDesc/publicationStmt")
    return {
        "title": plain(find(title, "title")), "author": plain(find(title, "author")),
        "published_by": "; ".join(dict.fromkeys(plain(e) for e in publication if name_of(e) in ("authority", "publisher"))),
        "license": LICENSE, "printed": printed, "scans": scans, "credits": credits, "corrections": changes}


# ---------------------------------------------------------------- body

class Work:
    """One edition file: its headings, sections and notes in reading order."""

    def __init__(self, data, path=""):
        self.path = path
        self.root = ET.fromstring(data)
        header = find(self.root, "teiHeader")
        self.problem = "no header" if header is None else license_problem(header)
        if self.problem:
            return
        self.header = read_header(header)
        editions = [d for d in find_all(find(self.root, "text/body"), "div") if d.get("type") == "edition"]
        if len(editions) != 1:
            raise PhiloError("%s: %d editions in one file" % (path, len(editions)))
        self.urn = editions[0].get("n")
        self.id = self.urn.rsplit(":", 1)[1].rsplit(".", 1)[0]
        self.heads, self.sections, self.notes = [], [], []
        self.hyphens = 0
        self._between = []
        self._read(editions[0], ())
        if self._between and self.sections:
            for m in self._between:
                self.sections[-1]["marks"].append(dict(m, at=len(self.sections[-1]["text"])))
        ids = [s["id"] for s in self.sections]
        if len(set(ids)) != len(ids):
            raise PhiloError("%s: a citation number is used twice" % path)

    def place(self, way):
        return self.urn + (":" + ".".join(n for _, n in way) if way else "")

    def _read(self, div, way):
        inner = [c for c in div if name_of(c) == "div"]
        if way and not inner:
            return self._section(div, way)
        if (div.text or "").strip():
            raise PhiloError("%s: text outside a section at %s" % (self.path, self.place(way)))
        for c in div:
            name = name_of(c)
            if name == "div":
                if not c.get("n"):
                    raise PhiloError("%s: a division without a number after %s" % (self.path, self.place(way)))
                self._read(c, way + ((c.get("subtype") or c.get("type"), c.get("n")),))
            elif name == "head":
                flow = Flow()
                flow.read(c)
                text, marks, spans = flow.result()
                self.heads.append({"in": self.place(way), "text": text, "editorial": spans})
                self._notes(flow, self.place(way))
            elif name == "note":
                self._note(c, self.place(way), None)
            elif name in ("pb", "lb", "cb", "milestone"):
                self._between.append({"type": name, **{k: c.get(k) for k in ("unit", "n") if c.get(k) is not None}})
            elif name is not None:
                raise PhiloError("%s: <%s> outside a section at %s" % (self.path, name, self.place(way)))
            if (c.tail or "").strip():
                raise PhiloError("%s: text outside a section at %s" % (self.path, self.place(way)))
        return None

    def _section(self, div, way):
        flow = Flow()
        flow.read(div)
        text, marks, spans = flow.result()
        self.hyphens += flow.hyphens
        marks = [dict(m, at=0) for m in self._between] + marks
        self._between = []
        section = {
            "id": self.place(way), "work": self.id, "book": way[0][1] if len(way) > 1 else None, "section": way[-1][1]}
        if len(way) > 2:
            section["divisions"] = [{"type": t, "n": n} for t, n in way]
        section.update(text=text, marks=marks, editorial=spans, notes=[])
        section["_lines"] = flow.lines
        self.sections.append(section)
        section["notes"] = self._notes(flow, section["id"])

    def _notes(self, flow, place):
        return [self._note(n["element"], place, n["at"]) for n in flow.notes]

    def _note(self, element, place, at, parent=None):
        """Record one note, and notes inside it after it."""
        flow = Flow(note=True)
        flow.read(element)
        text, marks, spans = flow.result()
        number = sum(1 for n in self.notes if n["in"] == place) + 1
        note = {"id": "%s#note%d" % (place, number), "work": self.id, "in": place, "at": at,
                "type": element.get("type"), "language": element.get(XML + "lang"), "text": text, "editorial": spans}
        if marks:
            note["marks"] = marks
        if parent:
            note["parent"] = parent
        self.notes.append(note)
        for inner in flow.notes:
            self._note(inner["element"], place, inner["at"], note["id"])
        return note["id"]


# ---------------------------------------------------------------- citations

def body_citations(work):
    """Citations the edition prints in brackets in the running text."""
    out, unread, previous = [], [], None
    for s in work.sections:
        for m in re.finditer(r"\(([^()]*)\)", s["text"]):
            if not re.search(r"\d|\bib(id)?\b", m.group(1)):
                continue
            found, previous = refs.parse(s["text"], previous, m.start(1), m.end(1))
            if not found:
                unread.append({"in": s["id"], "raw": m.group(0)})
            for c in found:
                out.append(citation(c, s["text"], "text", s["id"], s["id"], {"start": c["start"], "end": c["end"]}))
    return out, unread


def citation(c, text, where, place, section, more):
    row = {"id": None, "philo_id": section, "where": where, "in": place, "raw": text[c["start"]:c["end"]], **more,
           "book": c["book"], "verses": [
               {k: v for k, v in zip(("chapter", "first", "last", "following"), p) if v is not None}
               for p in c["places"]]}
    if c.get("same"):
        row["ibid"] = True
    return row


def page_lines(work):
    """Page number -> [(line number or None, section index)], one row for each line start that the source shows."""
    pages, page = collections.defaultdict(list), None
    for i, s in enumerate(work.sections):
        marks = [m for m in s["marks"] if m["type"] in ("pb", "lb")]
        numbered = {m["at"] for m in marks}
        # A section that begins in the middle of a line belongs to that line; a page that begins with it comes first.
        opening = max((k + 1 for k, m in enumerate(marks) if m["type"] == "pb" and m["at"] == 0), default=0)
        events = [(m["at"], k, 0 if m["type"] == "pb" else 1, m.get("n")) for k, m in enumerate(marks)]
        events += [(at, 0, 2, None) for at in s["_lines"] if at not in numbered]
        events.append((0, opening - 0.5, 3, None))
        for at, _, kind, n in sorted(events, key=lambda e: e[:3]):
            if kind == 0:
                page = n
                pages[page].append((1, i))
            elif kind == 3:
                pages[page].append(("section", i))
            elif not (kind == 2 and at == 0):
                n = (n or "").translate(MISREAD)
                pages[page].append((int(n) if n.isdigit() else None, i))
    return pages


def sections_of_line(rows, line):
    """The sections (indexes) in which a printed line can stand. One index means that it is certain."""
    before = max((k for k, r in enumerate(rows) if isinstance(r[0], int) and r[0] <= line), default=None)
    if before is None:
        return []
    after = next((k for k in range(before + 1, len(rows)) if isinstance(rows[k][0], int)), len(rows))
    known = [r[0] for r in rows if isinstance(r[0], int)]
    if known != sorted(set(known)):
        return []  # a misread line number
    starts = [k for k in range(before, after) if rows[k][0] != "section"]
    low, high = rows[before][0], rows[after][0] if after < len(rows) else None
    if high is not None and high - low == after - before:
        starts = list(range(before, after))  # each section here begins a line of its own
    if high is not None and high - low == len(starts):
        first = starts[line - low]
        stop = next((k for k in starts if k > first), after)
        return sorted({r[1] for r in rows[first:stop]})
    last = rows[after][1] if after < len(rows) else rows[-1][1]
    return sorted({r[1] for r in rows[before:after]} | {last})


def apparatus_citations(work):
    """Citations in the editors' list of sources under the page: "17 Deut. 13,12 sqq."."""
    out, pages = [], page_lines(work)
    page_of, page = {}, None
    for s in work.sections:
        marks = sorted((m for m in s["marks"] if m["type"] == "pb"), key=lambda m: m["at"])
        for note_id in s["notes"]:
            at = next(n["at"] for n in work.notes if n["id"] == note_id)
            page_of[note_id] = ([page] + [m["n"] for m in marks if m["at"] < at])[-1]
        page = ([page] + [m["n"] for m in marks])[-1]
    for note in work.notes:
        if note["type"] == "marginal":
            continue
        text, previous, start = note["text"], None, 0
        for line in text.split("\n"):
            end = start + len(line)
            found, _ = refs.parse(text, None, start, end)
            entry_end, entry = start, None
            for c in found:
                between = text[entry_end:c["start"]]
                numbers = [m for m in LINE_NUMBER.finditer(between) if LINE_ENTRY.match(between, m.end())]
                if numbers:
                    m = numbers[-1]
                    entry = (int(m.group(1)), int(m.group(2) or m.group(1)))
                elif not (entry and re.fullmatch(r"[\s.;,]*(?:(?:sqq?|ss?|et|cf|al)\b[\s.;,]*)*", between)):
                    entry = None
                entry_end = c["end"]
                if entry is None:
                    continue  # part of a remark, such as a quotation from Origen's homilies
                page = page_of.get(note["id"])
                where = sections_of_line(pages.get(page, []), entry[0]) if page else []
                ids = [work.sections[i]["id"] for i in where]
                more = {"start": c["start"], "end": c["end"], "page": page, "lines": list(entry)}
                if len(ids) != 1:
                    more["candidates"] = ids
                out.append(citation(c, text, "apparatus", note["id"], ids[0] if len(ids) == 1 else None, more))
            start = end + 1
    return out


def exchange_verses(row, last_verse):
    """((chapter, verse) in Hebrew numbers, reason) for each verse a citation names.

    `last_verse` is {(book, chapter): its last verse in Swete's Septuagint}, whose numbers the edition uses.
    """
    for v in row["verses"]:
        if "first" not in v:
            yield None, "a whole chapter, or a verse number that cannot be read"
            continue
        last = v["last"] + (1 if v.get("following") in ("s", "sq") else 0)
        for n in range(v["first"], last + 1):
            if last_verse and n > last_verse.get((row["book"], v["chapter"]), 0):
                yield None, "no such verse; a misprint or a misreading"
            else:
                yield refs.hebrew_verse(row["book"], v["chapter"], n)


# ---------------------------------------------------------------- packs

def with_brackets(text, spans):
    """The text with the editors' additions in angle brackets, as they are printed."""
    marks = [(s["start"], 1, "\u27e8") for s in spans if s["type"] in ("add", "supplied") and s["start"] < s["end"]]
    marks += [(s["end"], 0, "\u27e9") for s in spans if s["type"] in ("add", "supplied") and s["start"] < s["end"]]
    for at, _, sign in sorted(marks, reverse=True):
        text = text[:at] + sign + text[at:]
    return text


def jsonl(rows):
    return "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows).encode("utf-8")


def cts_titles(data):
    """The titles in a work's CTS catalogue file."""
    ti = "{http://chs.harvard.edu/xmlns/cts}"
    root = ET.fromstring(data)
    return [{"language": e.get(XML + "lang"), "title": plain(e)} for e in root.findall(ti + "title")] + [
        {"language": e.get(XML + "lang"), "title": plain(e.find(ti + "label"))}
        for e in root.findall(ti + "translation") if e.find(ti + "label") is not None]


def load_source(folder, lock):
    """{path: bytes} of every pinned file, after checking each."""
    out = {}
    for f in lock["files"]:
        path = Path(folder) / f["path"]
        if not path.is_file():
            raise PhiloError("missing source file %s; run fetch" % f["path"])
        data = path.read_bytes()
        if len(data) != f["size"] or oa.sha256_bytes(data) != f["sha256"]:
            raise PhiloError("source file differs from the pinned one: %s" % f["path"])
        out[f["path"]] = data
    return out


def compile_works(source, lock):
    works, excluded = [], []
    for f in lock["files"]:
        if f["role"] != "text":
            continue
        try:
            work = Work(source[f["path"]], f["path"])
        except UnknownElement as e:
            raise PhiloError("%s: unknown element <%s>" % (f["path"], e))
        if work.problem:
            excluded.append({"path": f["path"], "reason": work.problem})
            continue
        work.file = f
        titles = f["path"].rsplit("/", 1)[0] + "/__cts__.xml"
        work.titles = cts_titles(source[titles]) if titles in source else []
        works.append(work)
    return works, excluded


def packs(source, lock):
    """{pack: {file name: bytes}} and the report. The same source always gives the same bytes."""
    works, excluded = compile_works(source, lock)
    cited, unread = [], []
    for w in works:
        rows, odd = body_citations(w)
        rows += apparatus_citations(w)
        for n, r in enumerate(rows, 1):
            r["id"] = "%s-c%d" % (w.id, n)
        cited += rows
        unread += odd
    septuagint, problems = philo_quotes.read_septuagint(source, lock, license_problem)
    excluded += problems
    inferred = philo_quotes.find(works, cited, septuagint) if septuagint else []

    work_rows, sections, notes = [], [], []
    for w in works:
        n_cited = [r for r in cited if r["id"].startswith(w.id + "-")]
        work_rows.append({
            "id": w.id, "urn": w.urn, "title": w.header["title"], "titles": w.titles, "language": "grc",
            "heads": w.heads, **{k: w.header[k] for k in w.header if k != "title"},
            "source": {"path": w.path, "sha256": w.file["sha256"], "url": raw_url(lock, w.path)},
            "counts": {
                "books": len({s["book"] for s in w.sections if s["book"]}), "sections": len(w.sections),
                "characters": sum(len(s["text"]) for s in w.sections),
                "words": sum(len(re.findall(r"[^\W\d_]+", s["text"])) for s in w.sections), "notes": len(w.notes),
                "additions": sum(e["type"] == "add" for s in w.sections for e in s["editorial"]),
                "gaps": sum(e["type"] == "gap" for s in w.sections for e in s["editorial"]),
                "source_citations": len(n_cited),
                "inferred": sum(r["philo_id"].startswith(w.urn + ":") for r in inferred)}})
        sections += [{k: v for k, v in s.items() if not k.startswith("_")} for s in w.sections]
        notes += w.notes

    report = {"excluded": excluded, "unread_citations": unread}
    native = {
        "works.jsonl": jsonl(work_rows), "sections.jsonl": jsonl(sections), "notes.jsonl": jsonl(notes),
        "citations-source.jsonl": jsonl(cited), "citations-inferred.jsonl": jsonl(inferred)}
    report["totals"] = {k.rsplit(".", 1)[0]: v.count(b"\n") for k, v in native.items()}
    report["hyphens_joined"] = sum(w.hyphens for w in works)

    last_verse = dict(refs.LAST_VERSE) if septuagint else {}
    for book, (_, _, places) in septuagint.items():
        for c, v in places:
            last_verse[book, c] = max(v, last_verse.get((book, c), 0))
    links, withheld, seen = {"source": [], "inferred": []}, collections.Counter(), set()
    for kind, rows in (("source", cited), ("inferred", inferred)):
        for r in rows:
            if r["philo_id"] is None:
                withheld["source: the line stands in more than one section, or its number cannot be read"] += 1
                continue
            if kind == "inferred" and r["confidence"] != "high":
                withheld["inferred: confidence is not high"] += 1
                continue
            for place, reason in exchange_verses(r, last_verse):
                if place is None:
                    withheld["%s: %s" % (kind, reason)] += 1
                    continue
                key = (r["philo_id"], r["book"], place)
                if key not in seen:
                    seen.add(key)
                    links[kind].append({"philo_id": r["philo_id"], "book": r["book"], "chapter": place[0],
                                        "verse": place[1], "kind": kind})
    order = {s["id"]: i for i, s in enumerate(sections)}
    for rows in links.values():
        rows.sort(key=lambda r: order[r["philo_id"]])
    title_of = {w.id: w.header["title"] for w in works}
    exchange = {
        "philo.jsonl": jsonl({"id": s["id"], "work": s["work"], "title": title_of[s["work"]], "book": s["book"],
                              "section": s["section"], "text": with_brackets(s["text"], s["editorial"])}
                             for s in sections),
        "citations-source.jsonl": jsonl(links["source"]), "citations-inferred.jsonl": jsonl(links["inferred"])}
    report["exchange"] = {"sections": len(sections), "source_links": len(links["source"]),
                          "inferred_links": len(links["inferred"]), "withheld": dict(sorted(withheld.items()))}

    credits = attribution(works, lock).encode("utf-8")
    licenses = licenses_text(lock).encode("utf-8")
    native.update({"report.json": oa.dump_json(report).encode("utf-8"), "ATTRIBUTION.md": credits, "LICENSES.txt": licenses})
    exchange.update({"ATTRIBUTION.md": credits, "LICENSES.txt": licenses})
    native["manifest.json"] = manifest(lock, native, "philo-v1", "Philo of Alexandria: Greek works")
    exchange["manifest.json"] = manifest(lock, exchange, "philo", "Philo of Alexandria: Greek works", {
        "verse_numbers": "Hebrew, as in Miqra according to the Masorah",
        # 1, or nothing: Exodus 21:16-17, 25:6-34 and Deuteronomy 14:14-28 still had Swete's numbers.
        "verse_numbers_version": 2,
        "inferred": "citations-inferred.jsonl holds automatic matches of words; none is certain"})
    for name, files in ((NATIVE, native), (EXCHANGE, exchange)):
        for file, data in files.items():
            if len(data) >= oa.MAX_FILE_SIZE:
                raise PhiloError("%s/%s is 50 MB or more" % (name, file))
    return {NATIVE: native, EXCHANGE: exchange}, report


def raw_url(lock, path):
    return "https://raw.githubusercontent.com/%s/%s/%s" % (lock["repository"], lock["commit"], path)


def manifest(lock, files, dataset, title, more=None):
    return oa.dump_json({
        "schema_version": 1, "id": dataset, "title": title, "language": "grc", "license": LICENSE,
        "license_url": LICENSE_URL,
        "attribution": "Philo Judaeus, ed. L. Cohn, P. Wendland and S. Reiter (Berlin, 1896-1915). Digital text: "
                       "First1KGreek, University of Leipzig and Perseus Digital Library, CC BY-SA 4.0, with corrections "
                       "by Gregory Crane. Changed: see ATTRIBUTION.md.",
        "sources": [{"url": "https://github.com/%s/tree/%s/%s" % (lock["repository"], lock["commit"], folder),
                     "commit": lock["commit"], "license": LICENSE} for folder in lock["folders"]],
        **(more or {}),
        "files": [dict({"name": n, "size": len(d), "sha256": oa.sha256_bytes(d)},
                       **({"rows": d.count(b"\n")} if n.endswith(".jsonl") else {})) for n, d in sorted(files.items())],
    }).encode("utf-8")


def attribution(works, lock):
    people = collections.OrderedDict()
    for w in works:
        for c in w.header["credits"]:
            for name in c["names"]:
                for role in c["roles"]:
                    people.setdefault((name, role), []).append(w.id)
    lines = [
        "# Philo of Alexandria: Attribution", "",
        "Everything in this pack is licensed under [CC BY-SA 4.0](%s). If you pass it on, give this credit, link to" % LICENSE_URL,
        "the license, say what you changed, and keep what you make from it under CC BY-SA 4.0.", "",
        "**Source:** [First1KGreek](https://github.com/%s/tree/%s/data/tlg0018), Open Greek and Latin Project," % (
            lock["repository"], lock["commit"]),
        "University of Leipzig, commit `%s`, CC BY-SA 4.0." % lock["commit"], "",
        "**Changes made:** the TEI files were turned into JSON lines; line ends became spaces; notes, page and line numbers",
        "and editorial marks were moved out of the text into their own fields; Unicode was normalised (NFC); Scripture",
        "citations were read out of the text and the apparatus. The words are the source's, misreadings included. Nobody",
        "named here endorses this pack or the changes.", "",
        "**Inferred quotations** were found by comparing the text with Swete's Septuagint (*The Old Testament in Greek*,",
        "ed. H. B. Swete, Cambridge) in the same repository and commit (`data/tlg0527`), CC BY-SA 4.0. None of its text is",
        "in the pack. The matches are automatic and unreviewed.", "",
        "## People and roles, as the source files name them", ""]
    for (name, role), ids in people.items():
        lines.append("- %s: %s%s" % (name, role, "" if len(ids) == len(works) else " (%s)" % ", ".join(
            dict.fromkeys(i.split(".")[1] for i in ids))))
    lines += ["", "## Works, printed editions and corrections", ""]
    for w in works:
        h = w.header
        printed = "; ".join("%s, vol. %s, ed. %s (%s: %s, %s)" % (
            p["title"], p["volume"], " and ".join(p["editors"]), p["place"], p["publisher"], p["date"]) for p in h["printed"])
        lines += ["### %s (%s)" % (h["title"], w.id), "", printed + ".", ""]
        lines += ["- %s, %s: %s" % (c["who"], c["when"], c["text"]) for c in h["corrections"]] + [""]
    return "\n".join(lines).rstrip() + "\n"


def licenses_text(lock):
    return """Philo of Alexandria: Greek works
================================

Every file in this pack: Creative Commons Attribution-ShareAlike 4.0 International
(CC BY-SA 4.0), %slegalcode

Source: First1KGreek, https://github.com/%s
Commit %s
Each of its source files states CC BY-SA 4.0 in its own header.

The license is given without warranties; see its section 5.
""" % (LICENSE_URL, lock["repository"], lock["commit"])


# ---------------------------------------------------------------- verify

def source_words(data):
    """All words of the edition outside notes, without spaces, found without the compiler's own code."""
    text = data.decode("utf-8")
    text = text[text.index("<body"):text.index("</body>")]
    out, depth, at = [], 0, 0
    for m in re.finditer(r"<!--.*?-->|<\?.*?\?>|<(/?)([A-Za-z]+)[^>]*?(/?)>", text, re.S):
        if not depth:
            out.append(text[at:m.start()])
        at = m.end()
        if m.group(2) == "note" and not m.group(3):
            depth += -1 if m.group(1) else 1
    out.append(text[at:] if not depth else "")
    words = "".join(out)
    for entity, sign in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&amp;", "&")):
        words = words.replace(entity, sign)
    return squeeze(words)


def squeeze(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", text))


def pack_words(work, sections):
    """The same from the pack: headings and sections in order, with rejected readings and joined hyphens put back."""
    heads = collections.defaultdict(list)
    for h in work["heads"]:
        heads[h["in"]].append(h)
    out, book = [], None

    def add(row):
        text = row["text"]
        back = [(s["start"], s["text"]) for s in row["editorial"] if s["type"] == "sic" and "text" in s]
        back += [(m["at"], m["n"]) for m in row.get("marks", ()) if m["type"] == "hyphen"]
        for at, words in sorted(back, reverse=True):
            text = text[:at] + words + text[at:]
        out.append(text)
    for h in heads[work["urn"]]:
        add(h)
    for s in sections:
        if s["book"] != book:
            book = s["book"]
            for h in heads["%s:%s" % (work["urn"], book)]:
                add(h)
        add(s)
    return squeeze("".join(out))


def rows_of(data):
    return [json.loads(line) for line in data.decode("utf-8").split("\n") if line]


def verify(source, built):
    """Problems found by comparing a built pack with its source, and one row of counts for each work."""
    problems, counts = [], []
    native, exchange = built[NATIVE], built[EXCHANGE]
    for name, files in built.items():
        listed = json.loads(files["manifest.json"].decode("utf-8"))["files"]
        if {f["name"] for f in listed} != set(files) - {"manifest.json"}:
            problems.append("%s: the manifest does not list the files that are there" % name)
        for f in listed:
            if f["name"] in files and oa.sha256_bytes(files[f["name"]]) != f["sha256"]:
                problems.append("%s/%s differs from the manifest" % (name, f["name"]))
    sections = collections.defaultdict(list)
    for s in rows_of(native["sections.jsonl"]):
        sections[s["work"]].append(s)
    notes = collections.Counter(n["work"] for n in rows_of(native["notes.jsonl"]))
    for w in rows_of(native["works.jsonl"]):
        data = source[w["source"]["path"]]
        text = data.decode("utf-8")
        want, have = source_words(data), pack_words(w, sections[w["id"]])
        n_sections = len(re.findall(r'<div\b[^>]*subtype="section"', text))
        n_notes = len(re.findall(r"<note\b[^>]*[^/]>", text))
        if want != have:
            at = next((i for i, (a, b) in enumerate(zip(want, have)) if a != b), min(len(want), len(have)))
            problems.append("%s: text differs at %d: %r, pack %r" % (w["id"], at, want[at - 20:at + 20], have[at - 20:at + 20]))
        if n_sections != len(sections[w["id"]]) or n_notes != notes[w["id"]]:
            problems.append("%s: %d sections and %d notes in the source, %d and %d in the pack" % (
                w["id"], n_sections, n_notes, len(sections[w["id"]]), notes[w["id"]]))
        counts.append((w["id"], w["title"], n_sections, n_notes, len(want)))
    ids = [s["id"] for rows in sections.values() for s in rows]
    if [r["id"] for r in rows_of(exchange["philo.jsonl"])] != ids:
        problems.append("the exchange pack does not hold the same sections in the same order")
    known = set(ids)
    for n in ("citations-source.jsonl", "citations-inferred.jsonl"):
        for r in rows_of(exchange[n]):
            if r["philo_id"] not in known or not all(isinstance(r[k], int) and r[k] > 0 for k in ("chapter", "verse")):
                problems.append("bad link %r" % r)
    return problems, counts


# ---------------------------------------------------------------- commands

def write_packs(built, out):
    for pack, files in built.items():
        folder = Path(out) / pack
        folder.mkdir(parents=True, exist_ok=True)
        strange = sorted(p.name for p in folder.iterdir() if p.name not in files)
        if strange:
            raise PhiloError("%s holds other files: %s" % (folder, ", ".join(strange)))
        for name, data in sorted(files.items()):
            (folder / name).write_bytes(data)


def read_packs(out):
    return {pack: {p.name: p.read_bytes() for p in sorted((Path(out) / pack).iterdir())} for pack in (NATIVE, EXCHANGE)}


def fetch(folder, lock, opener=urllib.request.urlopen):
    for f in lock["files"]:
        path = Path(folder) / f["path"]
        if path.is_file() and oa.sha256_file(path) == f["sha256"]:
            continue
        with opener(raw_url(lock, f["path"])) as r:
            data = r.read()
        if oa.sha256_bytes(data) != f["sha256"]:
            raise PhiloError("downloaded file differs from the pinned one: %s" % f["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def make_lock(folder, commit, date):
    """The pinned files of a checkout: Philo's Greek works, and the Septuagint books used for comparison."""
    base, files = Path(folder), []
    for path in sorted(base.glob("data/tlg0018/*/*")):
        if "-grc" in path.name or path.name == "__cts__.xml":
            files.append((path, "text" if "-grc" in path.name else "titles"))
    for book, work in philo_quotes.SEPTUAGINT.items():
        files.append((base / "data/tlg0527" / work / ("tlg0527.%s.1st1K-grc1.xml" % work), "septuagint " + book))
    return {
        "repository": "OpenGreekAndLatin/First1KGreek", "commit": commit, "commit_date": date, "license": LICENSE,
        "folders": ["data/tlg0018", "data/tlg0527"],
        "files": [{"path": p.relative_to(base).as_posix(), "role": role, "size": p.stat().st_size,
                   "sha256": oa.sha256_file(p)} for p, role in files]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("fetch", "build", "verify", "lock"):
        c = commands.add_parser(name)
        c.add_argument("--source", required=True, help="folder of the source files; a First1KGreek checkout will do")
        if name in ("build", "verify"):
            c.add_argument("--out", required=True, help="folder for the packs, outside this repository")
        if name == "lock":
            c.add_argument("--commit", required=True)
            c.add_argument("--date", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "lock":
            LOCK.parent.mkdir(exist_ok=True)
            LOCK.write_text(oa.dump_json(make_lock(args.source, args.commit, args.date)), encoding="utf-8")
            return 0
        lock = oa.read_json(LOCK)
        if args.command == "fetch":
            fetch(args.source, lock)
            return 0
        source = load_source(args.source, lock)
        if args.command == "build":
            built, report = packs(source, lock)
            write_packs(built, args.out)
            print(oa.dump_json(report), end="")
        else:
            built = read_packs(args.out)
        problems, counts = verify(source, built)
    except (PhiloError, OSError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    if args.command == "verify":
        for row in counts:
            print("%s\t%s\t%d sections\t%d notes\t%d characters" % row)
    for p in problems:
        print("problem: " + p, file=sys.stderr)
    print("%d works compared with the source, %d problems" % (len(counts), len(problems)))
    if problems:
        return 1
    # The gate of integrity/README.md: nothing lost, hidden, relabeled or changed.
    sys.path.append(str(ROOT / "integrity"))
    from check import held
    for pack, folder in (("philo-whole", NATIVE), ("philo-exchange", EXCHANGE)):
        held(pack, Path(args.out) / folder)
    return 0


if __name__ == "__main__":
    sys.exit(main())
