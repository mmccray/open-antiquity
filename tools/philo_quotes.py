"""Likely quotations of the Greek Old Testament in Philo, found by comparing words with Swete's Septuagint.

A match is a run of at least MIN_WORDS words that are the same in both texts, apart from accents, breathings, capitals
and punctuation. Nothing here is certain: Philo's Bible was not Swete's,
and a run of common words can agree by chance.
"""
import bisect
import collections
import re
import unicodedata
import xml.etree.ElementTree as ET

from tei_flow import TEI, name_of

# Books that Cohn and Wendland's edition cites, and their numbers in First1KGreek's data/tlg0527.
SEPTUAGINT = {
    "GEN": "tlg001", "EXO": "tlg002", "LEV": "tlg003", "NUM": "tlg004", "DEU": "tlg005", "JOS": "tlg006", "JDG": "tlg008",
    "1SA": "tlg011", "2SA": "tlg012", "1KI": "tlg013", "2KI": "tlg014", "PSA": "tlg027", "PRO": "tlg029", "JOB": "tlg032",
    "HOS": "tlg036", "ZEC": "tlg046", "ISA": "tlg048", "JER": "tlg049"}
METHOD = "same-words-v1"
MIN_WORDS = 6
SURE_WORDS = 9
GREEK = re.compile("[\u0370-\u03ff\u1f00-\u1fff\u0300-\u036f]+")


def words_of(text):
    """[(word without accents or capitals, start, end)]"""
    out = []
    for m in GREEK.finditer(text):
        w = "".join(c for c in unicodedata.normalize("NFD", m.group()) if c.isalpha()).lower().replace("\u03c2", "\u03c3")
        if w:
            out.append((w, m.start(), m.end()))
    return out


def verse_text(element):
    """All text of an element but its notes and headings."""
    out = [element.text or ""]
    for child in element:
        if name_of(child) not in ("note", "head", None):
            out.append(verse_text(child))
        out.append(child.tail or "")
    return "".join(out)


def read_septuagint(source, lock, license_problem):
    """{book: (words, starts, places)}, and files left out because of their license."""
    books, problems = {}, []
    for f in lock["files"]:
        if not f["role"].startswith("septuagint "):
            continue
        root = ET.fromstring(source[f["path"]])
        problem = license_problem(root.find(TEI + "teiHeader"))
        if problem:
            problems.append({"path": f["path"], "reason": problem})
            continue
        words, starts, places = [], [], []
        for chapter in root.iter(TEI + "div"):
            if chapter.get("subtype") != "chapter":
                continue
            for verse in chapter:
                if verse.get("subtype") != "verse" or not re.fullmatch(r"\d+", verse.get("n") or "") \
                        or not chapter.get("n", "").isdigit():
                    continue  # a verse such as "35a" has no number in the Hebrew
                starts.append(len(words))
                places.append((int(chapter.get("n")), int(verse.get("n"))))
                words += [w for w, _, _ in words_of(verse_text(verse))]
        books[f["role"].split()[1]] = (words, starts, places)
    return books, problems


def find(works, cited, septuagint):
    """Rows for citations-inferred.jsonl, in reading order."""
    index = collections.defaultdict(list)
    for book, (words, _, _) in septuagint.items():
        for i in range(len(words) - MIN_WORDS + 1):
            index[tuple(words[i:i + MIN_WORDS])].append((book, i))
    skip, named = collections.defaultdict(list), collections.defaultdict(set)
    for c in cited:
        if c["where"] == "text":
            skip[c["philo_id"]].append((c["start"], c["end"]))
        if c["philo_id"]:
            for v in c["verses"]:
                if "first" in v:
                    named[c["philo_id"]] |= {(c["book"], v["chapter"], n) for n in range(v["first"], v["last"] + 1)}
    out = []
    for work in works:
        n = 0
        for s in work.sections:
            words = [w for w in words_of(s["text"]) if not any(a <= w[1] < b for a, b in skip[s["id"]])]
            for first, length, hits in runs([w[0] for w in words], index, septuagint):
                n += 1
                out.append(row(work, s, n, words[first][1], words[first + length - 1][2], length, hits, named[s["id"]]))
    return out


def runs(words, index, septuagint):
    """(first word, number of words, places) of the longest runs, from left to right."""
    at = 0
    while at + MIN_WORDS <= len(words):
        best, places = 0, []
        for book, i in index.get(tuple(words[at:at + MIN_WORDS]), ()):
            other, k = septuagint[book][0], MIN_WORDS
            while at + k < len(words) and i + k < len(other) and words[at + k] == other[i + k]:
                k += 1
            if k > best:
                best, places = k, []
            if k == best:
                places.append(verses(septuagint[book], book, i, k))
        if best:
            yield at, best, places
            at += best
        else:
            at += 1


def verses(text, book, first, length):
    """(book, [(chapter, verse)]) of a run: each verse that holds four words of it or more, or else the fullest."""
    _, starts, places = text
    count = collections.OrderedDict()
    for i in range(first, first + length):
        place = places[bisect.bisect_right(starts, i) - 1]
        count[place] = count.get(place, 0) + 1
    kept = [p for p, k in count.items() if k >= 4]
    return book, kept or [max(count, key=lambda p: count[p])]


def row(work, section, n, start, end, length, hits, named):
    quoted = section["text"].rfind("\u201e", 0, start + 1) > section["text"].rfind("\u201c", 0, start)
    book, found = hits[0]
    agrees = any((b, c, v) in named for b, places in hits for c, v in places)
    if agrees:  # the edition itself names one of the places where the words stand
        book, found = next((b, p) for b, p in hits if any((b, c, v) in named for c, v in p))
    unique = len(hits) == 1
    if (agrees and unique) or (unique and length >= (SURE_WORDS if quoted else 2 * MIN_WORDS)):
        confidence = "high"
    elif unique and (quoted or length >= SURE_WORDS):
        confidence = "medium"
    else:
        confidence = "low"
    r = {"id": "%s-q%d" % (work.id, n), "philo_id": section["id"], "start": start, "end": end, "book": book,
         "verses": [{"chapter": c, "first": v, "last": v} for c, v in found], "method": METHOD, "words": length,
         "in_quotation_marks": quoted, "agrees_with_source": agrees, "confidence": confidence, "certain": False}
    if not unique:
        r["also_in"] = [{"book": b, "chapter": p[0][0], "verse": p[0][1]} for b, p in hits if (b, p) != (book, found)][:10]
    return r
