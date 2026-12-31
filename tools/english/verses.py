"""Which verse of the Hebrew or Greek an English verse is, and where in its sentence another one begins.

A verse is book * 1000000 + chapter * 1000 + verse, in both numberings: books 0 to 38 in the order of the
Tanakh and 100 to 126, the New Testament. The English side has the numbers its translation prints.
"""
import re
from collections import Counter

TANAKH = "GEN EXO LEV NUM DEU JOS JDG 1SA 2SA 1KI 2KI ISA JER EZK HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL " \
         "PSA PRO JOB SNG RUT LAM ECC EST DAN EZR NEH 1CH 2CH"
NEW_TESTAMENT = "MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV"
BOOKS = {**{c: i for i, c in enumerate(TANAKH.split())}, **{c: 100 + i for i, c in enumerate(NEW_TESTAMENT.split())}}
CODES = {i: c for c, i in BOOKS.items()}
OPENING = "“‘(["


def key(code, chapter, verse):
    return BOOKS[code] * 1000000 + chapter * 1000 + verse


def ref(k):
    return "%s %d:%d" % (CODES[k // 1000000], k // 1000 % 1000, k % 1000)


def read_ref(s):
    m = re.fullmatch(r"(\w{3}) (\d+):(\d+)", s)
    if not m or m.group(1) not in BOOKS:
        raise ValueError("not a verse: %r" % s)
    return key(m.group(1), int(m.group(2)), int(m.group(3)))


class Part:
    """A stretch of an English verse that is one verse of the Hebrew or Greek. start and end are None where the
    words of two verses are mixed in the English; miqra is None where there is no such verse."""

    def __init__(self, miqra, start, end, basis):
        self.miqra, self.start, self.end, self.basis = miqra, start, end, basis

    def __repr__(self):
        return repr(tuple(self))

    def __iter__(self):
        return iter((self.miqra, self.start, self.end, self.basis))

    def __eq__(self, other):
        return tuple(self) == tuple(other)


def from_words(text, words):
    """The parts of a verse, from its words in the order of the source: [(miqra or None, (from, to) or None)].
    A verse less than half of whose words are in Miqra's text is not there: stray likenesses do not make it so."""
    linked = [(m, s) for m, s in words if m is not None]
    if not linked or len(linked) * 2 < len(words):
        return []
    keys = list(dict.fromkeys(m for m, _ in linked))
    if len(keys) == 1:
        return [Part(keys[0], 0, len(text), "words")]
    reach = {}
    for k in keys:
        there = [s for m, s in linked if m == k and s]
        if there:
            reach[k] = min(a for a, _ in there), max(b for _, b in there)
    ordered = sorted(reach, key=lambda k: (reach[k], k))
    if len(reach) < len(keys) or any(reach[a][1] > reach[b][0] for a, b in zip(ordered, ordered[1:])):
        return [Part(k, None, None, "words") for k in sorted(keys)]
    keys, reach = ordered, [reach[k] for k in ordered]
    cuts = [0]
    for a, _ in reach[1:]:
        while a and text[a - 1] in OPENING:
            a -= 1
        cuts.append(a)
    return [Part(k, a, b, "words") for k, a, b in zip(keys, cuts, [*cuts[1:], len(text)])]


def read_table(text):
    """Parts found by reading: "1KI 18:33 TAB 1KI 18:33 TAB 1KI 18:34 = and said, Fill". See kjv-verses.tsv."""
    out = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        verse, *parts = line.split("\t")
        there = []
        for n, p in enumerate(parts):
            miqra, _, begins = p.partition(" = ")
            if bool(n) != bool(begins):
                raise ValueError("every part but the first says how it begins: " + line)
            there.append((read_ref(miqra), begins))
        if read_ref(verse) in out or not there:
            raise ValueError("twice, or without a part: " + line)
        out[read_ref(verse)] = there
    return out


def from_reading(text, there):
    if len(there) == 2 and there[1][1] == "?":
        return [Part(k, None, None, "read") for k, _ in there]
    cuts = [0]
    for _, begins in there[1:]:
        if text.count(begins) != 1:
            raise ValueError("%r is not once in %r" % (begins, text))
        at = text.index(begins)
        if at <= cuts[-1]:
            raise ValueError("%r is out of order in %r" % (begins, text))
        cuts.append(at)
    return [Part(k, a, b, "read") for (k, _), a, b in zip(there, cuts, [*cuts[1:], len(text)])]


def relations(parts):
    """{english: relation}: same, renumbered, split (parts of two or more verses), joined (one of several English verses
    in one verse), split+joined, or absent."""
    shared = Counter(p.miqra for ps in parts.values() for p in ps if p.miqra is not None)
    out = {}
    for verse, ps in parts.items():
        there = [p.miqra for p in ps if p.miqra is not None]
        what = [w for w, yes in (("split", len(there) > 1), ("joined", any(shared[m] > 1 for m in there))) if yes]
        out[verse] = "+".join(what) if what else "absent" if not there else "same" if there[0] == verse else "renumbered"
    return out


def check(texts, parts):
    """Nothing lost and nothing twice: every verse has an entry, and where its parts have places, they are the whole sentence."""
    if set(texts) != set(parts):
        raise ValueError("verses without an entry: %s" % [ref(k) for k in sorted(set(texts) ^ set(parts))[:5]])
    for verse, ps in parts.items():
        if not ps:
            raise ValueError("%s has no entry" % ref(verse))
        placed = [(p.start, p.end) for p in ps if p.start is not None]
        if placed and (len(placed) != len(ps) or placed[0][0] != 0 or placed[-1][1] != len(texts[verse])
                       or any(a[1] != b[0] for a, b in zip(placed, placed[1:]))):
            raise ValueError("%s: its parts are not the whole verse" % ref(verse))
