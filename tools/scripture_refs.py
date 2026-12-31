"""Scripture citations as Latin editions print them, and the Hebrew Bible's verse numbers for them."""
import re

# Abbreviations in Cohn and Wendland's edition. Some were turned into Greek letters when the text was digitised.
BOOKS = {
    "GEN": "Gen Genes Genesis", "EXO": "Exod Ex Exodus", "LEV": "Lev Levit Leviticus", "NUM": "Num Numeri νυμ",
    "DEU": "Deut Deuter Deuteron δευτ", "JOS": "Ios Jos Iosue", "JDG": "Iud Iudic Judic", "PSA": "Ps Psalm Psalmi",
    "PRO": "Prov Proverb", "JOB": "Iob Job", "ISA": "Ies Iesai Esai Jes Isai", "JER": "Ier Jer Ierem", "HOS": "Hos Os",
    "ZEC": "Zach Zachar",
}
KINGS = {"I": "1SA", "II": "2SA", "III": "1KI", "IV": "2KI"}
ABBREVIATION = {a: code for code, names in BOOKS.items() for a in names.split()}

_BOOK = r"(?:(?P<reg>IV|III|II|I) ?Reg(?:n|um)?|(?P<book>%s))(?![^\W\d_])" % "|".join(sorted(ABBREVIATION, key=len, reverse=True))
_SAME = r"(?P<same>ibidem|ibid|ib)(?![^\W\d_])"
HEAD = re.compile(r"(?<![^\W_])(?:%s|%s)\.?\s*(?:v\.\s*)?" % (_BOOK, _SAME))
CHAPTER_VERSE = re.compile(r"(\d{1,3})\s*,\s*(\d{1,3})")
NUMBER = re.compile(r"(\d{1,3})(?!\d)")
DASH = re.compile(r"\s*[-\u2013\u2014]\s*(\d{1,3})(?!\d)(?!\s*,\s*\d)")
MORE = re.compile(r"\s*\.\s*(?=\d)")
FOLLOWING = re.compile(r"\s*(sqq|sq|ss|s)\b\.?")
LONGEST_CHAPTER = 176
# In "17 Deut. 13,12. 18 Lev. 19,28" the 18 is the next line that is commented on, not a verse.
NEXT_ENTRY = re.compile(r"\s*\d{1,3}(?:\s*[-\u2013\u2014]\s*\d{1,3})?\s+(?:sqq?\.\s*|ss?\.\s*)?(?!(?:sqq?|ss?|al|et|om|\u03bf\u03bc)\b)[^\W\d_]")
OMITTED = re.compile(r"\s*,?\s*(?:om|\u03bf\u03bc)\.\s*(\d{1,3})")


def parse(text, previous=None, start=0, end=None):
    """Every citation in text[start:end], as (citations, last place).

    A citation has `start`, `end`, `book`, `places` and perhaps `same`: it says "ibid." and was read with the
    citation before it. A place is (chapter, first, last, following): verses first to last of a chapter, all of it
    if first is None; `following` is "s", "ss", "sq" or "sqq" where the edition says that more verses follow.
    `previous` and the last place are (book, chapter, first, last), or None.
    """
    end = len(text) if end is None else end
    out, at = [], start
    while True:
        m = HEAD.search(text, at, end)
        if not m:
            return out, previous
        at = m.end()
        same = bool(m.group("same"))
        if same and previous is None:
            continue
        if same:
            book, chapter = previous[0], previous[1]
        else:
            book, chapter = KINGS[m.group("reg")] if m.group("reg") else ABBREVIATION[m.group("book")], None
        places, at = _places(text, at, end, chapter)
        if not places:
            if not same:
                continue
            places = [(previous[1], previous[2], previous[3], None)]
            at = len(text[:m.end()].rstrip())
        c = {"start": m.start(), "end": at, "book": book, "places": places}
        if same:
            c["same"] = True
        out.append(c)
        last = places[-1]
        previous = (book, last[0], last[1], last[2])


def _places(text, at, end, chapter):
    places, done = [], at
    while True:
        m = CHAPTER_VERSE.match(text, at, end)
        if m:
            chapter, first = int(m.group(1)), int(m.group(2))
        else:
            m = NUMBER.match(text, at, end)
            if not m or re.compile(r"\s*,\s*[^\W\d_]").match(text, m.end(), end):  # "21,ὁ": the verse is unreadable
                return places, done
            if chapter is None:
                return places + [(int(m.group(1)), None, None, None)], m.end()
            first = int(m.group(1))
        at, last, following = m.end(), first, None
        d = DASH.match(text, at, end)
        if d and int(d.group(1)) > LONGEST_CHAPTER:  # "6,13 — 819" for 8,19: only the first verse is sure
            at = d.end()
        elif d and int(d.group(1)) > first:
            at, last = d.end(), int(d.group(1))
        f = FOLLOWING.match(text, at, end)
        if f:
            at, following = f.end(), f.group(1)
        o = OMITTED.match(text, at, end)
        if o and first < int(o.group(1)) < last:
            left_out = int(o.group(1))
            places += [(chapter, first, left_out - 1, None), (chapter, left_out + 1, last, following)]
            at = o.end()
        else:
            places.append((chapter, first, last, following))
        more = MORE.match(text, at, end) if not following else None
        if not more or (NEXT_ENTRY.match(text, more.end(), end) and not CHAPTER_VERSE.match(text, more.end(), end)):
            return places, at
        at, done = more.end(), at


# ---------------------------------------------------------------- verse numbers

def _shift(first, last, chapter, by):
    return lambda c, v: (chapter if chapter else c, v + by) if first <= v <= last else None


# Where the edition's numbers (those of Swete's Septuagint) differ from the Hebrew ones of the Westminster
# Leningrad Codex. (book, chapter): rules; a verse that no rule covers keeps its number.
RULES = {
    ("GEN", 31): [_shift(55, 55, 32, -54)],
    ("GEN", 32): [_shift(1, 32, 32, 1)],
    ("EXO", 8): [_shift(1, 4, 7, 25), _shift(5, 32, 8, -4)],
    ("EXO", 21): [_shift(16, 16, 21, 1), _shift(17, 17, 21, -1)],  # the two stand in the other order
    ("EXO", 22): [_shift(1, 1, 21, 36), _shift(2, 31, 22, -1)],
    ("EXO", 25): [_shift(6, 34, 25, 1)],  # Swete has no verse for the Hebrew 25:6
    ("LEV", 6): [_shift(1, 7, 5, 19), _shift(8, 30, 6, -7), _shift(31, 40, 7, -30)],
    ("LEV", 7): [_shift(1, 28, 7, 10)],
    ("NUM", 13): [_shift(1, 1, 12, 15), _shift(2, 34, 13, -1)],
    ("NUM", 16): [_shift(36, 50, 17, -35)],
    ("NUM", 17): [_shift(1, 13, 17, 15)],
    ("DEU", 12): [_shift(32, 32, 13, -31)],
    ("DEU", 13): [_shift(1, 18, 13, 1)],
    ("DEU", 14): [_shift(14, 28, 14, 1)],
    ("DEU", 22): [_shift(30, 30, 23, -29)],
    ("DEU", 23): [_shift(1, 25, 23, 1)],
    ("DEU", 29): [_shift(1, 1, 28, 68), _shift(2, 29, 29, -1)],
    ("1SA", 24): [_shift(1, 22, 24, 1)],
}
# Places where the two texts are arranged differently and no rule gives one sure verse.
UNSURE = [
    ("EXO", 28, 23, 99, "the Greek of Exodus 28:23-43 is shorter and numbered otherwise"),
    ("EXO", 36, 9, 99, "the Greek of Exodus 36-40 is in another order"),
    ("EXO", 37, 1, 99, "the Greek of Exodus 36-40 is in another order"),
    ("EXO", 38, 1, 99, "the Greek of Exodus 36-40 is in another order"),
    ("EXO", 39, 1, 99, "the Greek of Exodus 36-40 is in another order"),
    ("EXO", 40, 1, 99, "the Greek of Exodus 36-40 is in another order"),
]


# Chapters whose last verses First1KGreek's Septuagint does not number, and the numbers they really reach.
LAST_VERSE = {
    ("GEN", 2): 25, ("GEN", 15): 21, ("GEN", 37): 36, ("GEN", 45): 28, ("EXO", 17): 16, ("EXO", 24): 18, ("EXO", 25): 40,
    ("DEU", 16): 22, ("DEU", 21): 23,
    ("DEU", 31): 30, ("NUM", 27): 23}


def hebrew_verse(book, chapter, verse):
    """((chapter, verse), None) in the numbers of Miqra according to the Masorah, or (None, reason)."""
    for b, c, first, last, reason in UNSURE:
        if (b, c) == (book, chapter) and first <= verse <= last:
            return None, reason
    if book == "PSA":
        chapter, verse = _psalm(chapter, verse)
    elif book == "JER" and chapter >= 25:
        return None, "the Greek of Jeremiah 25-51 is in another order"
    for rule in RULES.get((book, chapter), ()):
        moved = rule(chapter, verse)
        if moved:
            chapter, verse = moved
            break
    # Miqra according to the Masorah counts four of the ten commandments as one verse.
    first = {("EXO", 20): 13, ("DEU", 5): 17}.get((book, chapter))
    if first and verse > first:
        verse = max(first, verse - 3)
    return (chapter, verse), None


def _psalm(chapter, verse):
    """Greek to Hebrew psalm numbers."""
    if chapter <= 8 or chapter >= 148:
        return chapter, verse
    if chapter == 9:
        return (9, verse) if verse <= 21 else (10, verse - 21)
    if chapter == 113:
        return (114, verse) if verse <= 8 else (115, verse - 8)
    if chapter == 114:
        return 116, verse
    if chapter == 115:
        return 116, verse + 9
    if chapter == 146:
        return 147, verse
    if chapter == 147:
        return 147, verse + 11
    return chapter + 1, verse
