"""Read Field's Hexapla as transcribed in mitkin89/field-hexapla: entries, footnotes, verses.

The structured files (data/) hold one entry for each Hebrew lemma. Two things in them need the page
files (transcription/) to be read right:
  - An entry that runs over a page is there in two parts. The second part was tied to the last lemma
    that already had text, so a lemma at the foot of a page lost its readings to the one before it.
  - Entries whose lemma was not found in the Hebrew text are missing altogether.
Only the paths in ALLOWED are ever opened: morphology/ is under another license.
"""
import functools
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ALLOWED = re.compile(r"LICENSE\.md|data/[A-Za-z_]+\.json|(?:transcription|footnotes-en)/[a-z-]+(?:/\d{4}\.txt)?")

# (id, USFM, OSIS, English, the source's file name), in the order of the Hebrew Bible
BOOKS = [(i, *b.split(" ", 2), None) for i, b in enumerate("""\
GEN Gen Genesis|EXO Exod Exodus|LEV Lev Leviticus|NUM Num Numbers|DEU Deut Deuteronomy|\
JOS Josh Joshua|JDG Judg Judges|1SA 1Sam 1 Samuel|2SA 2Sam 2 Samuel|1KI 1Kgs 1 Kings|2KI 2Kgs 2 Kings|\
ISA Isa Isaiah|JER Jer Jeremiah|EZK Ezek Ezekiel|HOS Hos Hosea|JOL Joel Joel|AMO Amos Amos|OBA Obad Obadiah|\
JON Jonah Jonah|MIC Mic Micah|NAM Nah Nahum|HAB Hab Habakkuk|ZEP Zeph Zephaniah|HAG Hag Haggai|\
ZEC Zech Zechariah|MAL Mal Malachi|PSA Ps Psalms|PRO Prov Proverbs|JOB Job Job|SNG Song Song of Songs|\
RUT Ruth Ruth|LAM Lam Lamentations|ECC Eccl Ecclesiastes|EST Esth Esther|DAN Dan Daniel|EZR Ezra Ezra|\
NEH Neh Nehemiah|1CH 1Chr 1 Chronicles|2CH 2Chr 2 Chronicles""".split("|"))]
BOOKS = [b[:4] + (re.sub("^2 ", "II ", re.sub("^1 ", "I ", b[3])).replace(" ", "_"),) for b in BOOKS]

HEADING = re.compile(r"\s*(?:CAP\.|CAPUT\b|PSALM\.|PSALMUS\b|\[CAP\.|PROV|ADDENDA|SUSANNA)")
SIGN_FORMS = str.maketrans({"∽": "÷", "⁓": "÷", "⌒": "÷"})
SIGN_PIECE = r"\d+(?:,\s*\d+)*"
MARK = re.compile(r"\^(\d+)")
FORTS = "(Forts.)"  # continued from the page before


class LicenseError(Exception):
    pass


def open_text(root, name):
    """A source file's text. Anything that is not CC BY 4.0 or public domain is refused."""
    if not ALLOWED.fullmatch(name):
        raise LicenseError("%s is outside the parts imported under CC BY 4.0" % name)
    return (Path(root) / name).read_text(encoding="utf-8")


def pages_of(root, folder, book_file):
    name = "%s/%s" % (folder, book_file.lower().replace("_", "-"))
    if not ALLOWED.fullmatch(name):
        raise LicenseError(name)
    return ["%s/%s" % (name, p.name) for p in sorted((Path(root) / name).glob("[0-9][0-9][0-9][0-9].txt"))]


def squash(text):
    return re.sub(r"\s+", "", text.translate(SIGN_FORMS))


def footnotes(text):
    """{(section, number): text} of a page file; a new chapter on the page starts a new section."""
    out, section, at = {}, 0, None
    for line in text.split("\n"):
        m = re.match(r"\[(\d+)\]\s*(.*)$", line)
        if HEADING.match(line):
            section += 1
        elif m:
            at = (section, int(m[1]))
            out[at] = m[2]
        elif at and line.strip() and not line.startswith(("[Bogen", "---", "TOM.")):
            out[at] += " " + line.strip()
    return out


def read_page(root, name):
    text = open_text(root, name)
    head = text.split("\n", 1)[0]
    page = re.search(r"S\. (\[?[\divxlc]+\]?)", head)
    out = {"leaf": Path(name).stem, "page": page[1] if page else "", "entries": [], "notes": {}}
    if "--- Fußnoten" in text:
        out["notes"] = footnotes(text.split("--- Fußnoten", 1)[1])
    if "--- Text" not in text:
        return out
    body = text.split("--- Text", 1)[1].split("--- Fußnoten", 1)[0]
    header = entry = None
    section = 0
    for line in body.split("\n"):
        line = line.strip().translate(SIGN_FORMS)
        if not line:
            continue
        if HEADING.match(line) and not line.startswith("Cap."):
            section, entry = section + 1, None
            continue
        if line.startswith("@"):
            header, entry = line[1:].strip(), None
            continue
        lemma = line[3:].strip().rstrip(".") if line.startswith("H: ") else None
        if lemma is not None or entry is None:
            entry = {"header": header or "", "hebrew": lemma or "", "latin": "", "lines": [], "leaf": out["leaf"],
                     "page": out["page"], "section": section, "first": not out["entries"]}
            out["entries"].append(entry)
        if lemma is None:
            if line.startswith("L: "):
                entry["latin"] = (entry["latin"] + " " + line[3:].strip()).strip()
            else:
                entry["lines"].append(line)
    return out


def printed_verse(header):
    """Field's own number as printed, without the transcriber's remarks: "36:1–8"."""
    header = re.sub(r"\((?:Forts\.|Nachtrag|Zeichenliste)[^()]*\)|\?", "", header)
    return re.sub(r"\s+", " ", header).strip()


ROMAN = dict(zip("ivxlc", (1, 5, 10, 50, 100)))


def roman(text):
    values = [ROMAN[c] for c in text.lower()]
    return sum(-v if v < n else v for v, n in zip(values, values[1:] + [0]))


def own_number(header):
    m = re.match(r"(\d+):(\d+)", header)
    return (int(m[1]), int(m[2])) if m else None


def second_number(header):
    """The other number Field prints in brackets, "(Hebr. vi. 3)" or "(16)": (chapter, verse) or None."""
    m = re.match(r"(\d+):", header)
    for inner in re.findall(r"\(([^()]*)\)", header):
        text = inner.strip()
        if text.startswith("Gr."):
            continue
        text = re.sub(r"^(?:Hebr\.\s*)?(?:v\.\s*)?", "", text)
        full = re.match(r"(\d+):(\d+)", text) or re.match(r"([ivxlc]+)\.\s*(\d+)$", text)
        if full:
            return (int(full[1]) if full[1].isdigit() else roman(full[1])), int(full[2])
        if m and re.fullmatch(r"\d+", text):
            return int(m[1]), int(text)
    return None


def hebrew_psalm(chapter, verse):
    """Field numbers the Psalms as the Greek does."""
    if chapter <= 8 or chapter >= 148:
        return chapter, verse
    if chapter == 9:
        return (9, verse) if verse <= 21 else (10, verse - 21)
    if chapter == 113:
        return (114, verse) if verse <= 8 else (115, verse - 8)
    if chapter in (114, 115):
        return 116, verse + 9 * (chapter - 114)
    if chapter == 147:
        return 147, verse + 11
    return chapter + 1, verse


def read_book(root, file):
    """(entries, loose footnotes) of one book.

    An entry: key ("1:3#0", its place in the source's data, or "0405@12:32", leaf and number, where the
    data lack it), verse as (chapter, verse) or None, field
    (Field's own number), header, hebrew, latin, words, kind and parts. A part is one page's share:
    leaf, page, text, notes ({number: (id, latin, english)})."""
    data = json.loads(open_text(root, "data/%s.json" % file))
    pages = [read_page(root, n) for n in pages_of(root, "transcription", file)]
    english = {Path(n).stem: n for n in pages_of(root, "footnotes-en", file)}
    known = data["notes"]
    entries, on_leaf = [], defaultdict(list)
    for ref, units in data["verses"].items():
        for i, u in enumerate(units):
            notes = {}
            for key in u["fn"]:
                notes.setdefault(int(key.rsplit(".", 1)[1]), (key, known[key]["la"], known[key]["en"]))
            verse = tuple(map(int, ref.split(":")))
            e = {"key": "%s#%d" % (ref, i), "missing": False, "order": (u["leaf"], 1000 + i), "verse": verse, "placed": verse,
                 "field": tuple(map(int, u["field"].split(":"))), "hebrew": u["h"], "latin": u["l"],
                 "words": (u["s"], u["e"]) if u["h"] else None, "header": "",
                 "kind": "signs" if u.get("signs") else "lemma" if u["h"] else "addition",
                 "continues": bool(u.get("cont")),
                 "parts": [{"leaf": u["leaf"], "page": u["pg"], "text": u["t"], "notes": notes}]}
            entries.append(e)
            on_leaf[u["leaf"]].append(e)

    # Which page entry is which source entry? What is left over is missing from the source's data.
    moved, last = [], None  # last: the entry a following page goes on with
    dropped = set()
    for page in pages:
        for order, p in enumerate(page["entries"]):
            signs = "Zeichenliste" in p["header"]
            text = " ".join(p["lines"])
            mine = find(on_leaf[page["leaf"]], p, text)
            goes_on = p["first"] and "Forts." in p["header"] and not p["hebrew"]
            if mine is None and not signs:
                missing = missing_lines(on_leaf[page["leaf"]], p["lines"])
                if goes_on and last is not None and missing:
                    last["parts"].append(page_part(page, p, missing, english, root))
                    last["latin"] = join(last["latin"], p["latin"])
                    continue
                if not missing and p["lines"] or not p["hebrew"] and not re.search(r"[α-ωa-z]", text):
                    continue  # nothing is missing, or a book's title
                mine = {"key": "%s@%s" % (page["leaf"], printed_verse(p["header"])), "missing": True,
                        "order": (page["leaf"], order), "verse": None, "placed": None, "field": own_number(p["header"]), "hebrew": p["hebrew"],
                        "latin": p["latin"], "words": None, "header": printed_verse(p["header"]),
                        "kind": "lemma" if p["hebrew"] else "addition", "continues": False,
                        "second": second_number(p["header"]), "parts": [page_part(page, p, missing, english, root)]}
                entries.append(mine)
            elif mine is None:
                # The first words of a list that goes on from the page before belong to that page's last sign.
                lead = re.split(r"(?:^|\s)%s\.\s" % SIGN_PIECE, p["lines"][0], maxsplit=1)[0].strip() if "Forts." in p["header"] and p["lines"] else ""
                before = [e for e in on_leaf["%04d" % (int(page["leaf"]) - 1)] if e["kind"] == "signs"]
                if lead and before and not lead.startswith("Cap."):
                    before[-1]["parts"].append(page_part(page, p, [lead], english, root))
                for chapter, verse, piece in sign_pieces(p):
                    if not any(squash(piece) == squash(e["parts"][0]["text"]) for e in on_leaf[page["leaf"]]):
                        entries.append({"key": "%s@%d:%d" % (page["leaf"], chapter, verse), "missing": True,
                                        "order": (page["leaf"], order), "verse": None, "placed": None, "field": (chapter, verse),
                                        "hebrew": "", "latin": "", "words": None, "header": "%d:%d" % (chapter, verse),
                                        "kind": "signs", "continues": False,
                                        "parts": [page_part(page, p, [piece], english, root)]})
                continue
            else:
                mine["header"] = mine["header"] or printed_verse(p["header"])
                mine["second"] = second_number(p["header"])
                mine["order"] = (page["leaf"], order)
                if goes_on and last is not None and mine["continues"]:
                    if (last["verse"], last["hebrew"]) != (mine["verse"], mine["hebrew"]):
                        moved.append({"entry": mine["key"], "to": last["key"], "leaf": page["leaf"]})
                    last["parts"] += mine["parts"]
                    last["latin"] = join(last["latin"], p["latin"])
                    dropped.add(id(mine))
                    continue
            last = mine
    entries = [e for e in entries if id(e) not in dropped]
    used = {n[0] for e in entries for part in e["parts"] for n in part["notes"].values()}
    loose = []
    for page in pages:
        translated = None
        for (section, number), latin in page["notes"].items():
            key = "%s.%d.%d" % (page["leaf"], section, number)
            if key not in used and not latin.startswith(FORTS):
                if translated is None:
                    translated = english_notes(root, english, page["leaf"])
                loose.append((key, latin, translated.get((section, number), "")))
    rest = continued(pages, functools.lru_cache(None)(lambda leaf: english_notes(root, english, leaf)))

    def whole(key, latin, translated):
        """A footnote with what stands on the next page."""
        more = rest.get(key, ("", ""))
        return key, known[key]["la"] if key in known else join_lines(latin, more[0]), join_lines(translated, more[1]) if translated else ""
    for e in entries:
        for part in e["parts"]:
            part["notes"] = {n: whole(*note) for n, note in part["notes"].items()}
    return entries, [whole(*note) for note in loose], moved


def join(a, b):
    if a.endswith("-"):
        return a[:-1] + b
    return (a + " " + b).strip()


def find(entries, p, text):
    """The source's entry for a page entry, or None."""
    want = squash(text)
    lemma = squash(p["hebrew"])
    same = [e for e in entries if squash(e["hebrew"]) == lemma and "seen" not in e] if lemma else \
           [e for e in entries if (e["continues"] or not e["hebrew"]) and "seen" not in e]
    for e in same:
        if squash(e["parts"][0]["text"]) == want:
            e["seen"] = True
            return e
    for e in same:  # a lemma's later lines can be entries of their own
        if e["parts"][0]["text"] and want.startswith(squash(e["parts"][0]["text"])):
            e["seen"] = True
            return e
    return None


def missing_lines(entries, lines):
    there = "|".join(squash(e["parts"][0]["text"]) for e in entries)
    return [line for line in lines if squash(line) not in there]


def continued(pages, english_of):
    """{key: (the rest of the Latin, the rest of the English)} of the footnotes that run over a page: "[24] (Forts.) in ...",
    the rest of the last note before it. The source's data have the rest of the Latin, and of the English only the first page."""
    out, last = {}, None
    for page in pages:
        for (section, number), latin in page["notes"].items():
            if not latin.startswith(FORTS):
                last = "%s.%d.%d" % (page["leaf"], section, number)
            elif last:
                english = english_of(page["leaf"]).get((section, number), "")
                was = out.get(last, ("", ""))
                out[last] = tuple(join_lines(a, b[len(FORTS):].strip() if b.startswith(FORTS) else "") for a, b in zip(was, (latin, english)))
    return out


def join_lines(a, b):
    return (a + " " + b).strip()


def english_notes(root, names, leaf):
    if leaf not in names:
        return {}
    return footnotes(open_text(root, names[leaf]).split("--- Fußnoten", 1)[-1])


def page_part(page, p, lines, english, root):
    text = " ".join(lines)
    translated, notes = english_notes(root, english, page["leaf"]), {}
    for number in map(int, MARK.findall(text)):
        near = sorted((abs(s - p["section"]), s) for s, n in page["notes"] if n == number)
        if near:
            section = near[0][1]
            notes[number] = ("%s.%d.%d" % (page["leaf"], section, number), page["notes"][section, number],
                             translated.get((section, number), ""))
    return {"leaf": page["leaf"], "page": page["page"], "text": text, "notes": notes}


def sign_pieces(p):
    m = re.match(r"(\d+)", p["header"])
    for line in p["lines"] if m else []:
        line = re.sub(r"^\s*Cap\.\s*[IVXL]+\.\s*", "", line)
        for verses, piece in re.findall(r"(?:^|\s)(%s)\.\s+(.*?)(?=\s%s\.\s|$)" % (SIGN_PIECE, SIGN_PIECE), line):
            for v in re.findall(r"\d+", verses):
                yield int(m[1]), int(v), piece.strip()


# ---------------------------------------------------------------- verses

def neighbours(evidence, field):
    """How far the nearest lemmas before and after move from Field's number: a set of (chapters, verses)."""
    chapter, verse = field
    out = set()
    if field in evidence:
        return {evidence[field].most_common(1)[0][0]}
    for step in (range(verse - 1, -1, -1), range(verse + 1, 180)):
        for v in step:
            if (chapter, v) in evidence:
                out.add(evidence[chapter, v].most_common(1)[0][0])
                break
    return out


def place(entries, psalms, verses, decisions):
    """Set each entry's verse. A verse number is Miqra's, which is the source's own Hebrew numbering.

    The source looked for each lemma in the Hebrew text, near Field's number. That settles most entries.
    An entry without a lemma was left at Field's own number even in chapters that Field and the Hebrew
    number differently, so it moves with the lemmas around it. A lemma found somewhere else than its
    neighbours lead one to expect is decided by hand (`decisions`) or stays without a verse."""
    doubtful = []

    def usual(field):
        return hebrew_psalm(*field) if psalms else field

    evidence = defaultdict(Counter)
    for e in entries:
        if e["placed"] and e["kind"] == "lemma":
            c, v = usual(e["field"])
            evidence[e["field"]][e["placed"][0] - c, e["placed"][1] - v] += 1
    for e in entries:
        if e["key"] in decisions:
            to = decisions[e["key"]]["verse"]
            e["verse"], e["how"] = tuple(map(int, to.split(":"))) if to else None, "decided"
            continue
        if not e["field"]:
            e["how"] = "none"
            continue
        c, v = usual(e["field"])
        shift = (e["placed"][0] - c, e["placed"][1] - v) if e["placed"] else None
        second = e.get("second")
        if e["kind"] == "lemma" and shift:
            others = Counter()
            for (fc, fv), found in evidence.items():
                if fc == e["field"][0] and abs(fv - e["field"][1]) <= 4:
                    others.update(found)
            others[shift] -= 1
            agreed = others[shift] > 0 and others[shift] >= max(others.values()) / 3
            if second and second == e["placed"] or agreed and not (second and shift == (0, 0) and others.most_common(1)[0][0] != shift) \
                    or shift == (0, 0) and not second and set(others) <= {shift}:
                e["how"] = "lemma"
            else:
                e["verse"], e["how"] = None, "doubtful"
        else:
            around = neighbours(evidence, e["field"])
            if len(around) == 1:
                (dc, dv), = around
                e["verse"], e["how"] = (c + dc, v + dv), "field" if (dc, dv) == (0, 0) else "shifted"
            elif not around:
                e["verse"], e["how"] = (c, v), "field"
            elif second and (second[0] - c, second[1] - v) in around:
                e["verse"], e["how"] = second, "shifted"
            else:
                e["verse"], e["how"] = None, "doubtful"
        if e["verse"] and not 1 <= e["verse"][1] <= verses.get(e["verse"][0], 0):
            e["verse"], e["how"] = None, "doubtful"
        if e["how"] == "doubtful" and e["placed"]:
            doubtful.append(e)
    return doubtful
