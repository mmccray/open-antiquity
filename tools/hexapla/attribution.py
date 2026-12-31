"""Split one of Field's entries into readings, each with the translator Field names.

Field prints the versions one after another, each behind an abbreviation:

    Ο΄. καὶ διεχώρισεν (Σ. διέστειλεν^11) ὁ θεὸς. Ἀ. Σ. καὶ διεχώρισεν ὁ θεός.^12

Four forms matter:
  column    "Ἀ. Σ. text": one reading for each translator named, with the same text
  variant   "(Σ. text)" inside a reading: a reading of its own, taken out of the one around it
  supplied  "※ Θ. text ↙": words of the hexaplaric Septuagint with the translator they come from;
            they stay in the Septuagint's text and also become a reading
  lead      words before the first abbreviation, which Field gives to nobody

Nothing is guessed. A name Field doubts, "Σ. (fort. Ἀ.)" or "[Ἀ.]", becomes `uncertain`; a collective
name such as "Οἱ Γ΄." or "Οἱ λοιποί" stays collective. docs/HEXAPLA.md lists the identifiers.
"""
import re
import unicodedata

VACAT = re.compile(r"(?:Vacat|Vacabat)\.?")
SIGNS = "※÷"
CLOSE = "↙"
FIRST_MARK = 0xE000  # footnote marks become one private character each while an entry is split
_Q = "[‘’᾽᾿'῾]?"
_P = "[΄´'′]"

# (identifier, pattern, how it must end). Patterns see letters without accents or breathings.
_LABELS = [(i, re.compile(p), end) for i, p, end in (
    ("septuagint", r"(?:%s[Οο]ι )?[ΟO]%s\.?" % (_Q, _P), ""),
    ("the-three", r"(?:%s[Οο]ι )?Γ%s\.?" % (_Q, _P), ""),
    ("quinta", r"(?:%sΗ )?[ΕE]%s\.?" % (_Q, _P), ""),
    ("sexta", r"(?:%sΗ )?[ϚϛS]%s\.?" % (_Q, _P), ""),
    ("septima", r"(?:%sΗ )?[ΖZ]%s\.?" % (_Q, _P), ""),
    ("aquila", r"%s[ΑA](?:κ)?\." % _Q, ""),
    ("symmachus", r"Σ(?:υμ)?\.", ""),
    ("theodotion", r"Θ%s?\." % _P, ""),
    ("lucian", r"Λ\.", ""),
    ("hebr", r"%sΕβρ\." % _Q, ""),
    ("anonymous", r"%sΑλλ\." % _Q, ""),
    ("scholion", r"(?:Schol|Aliud schol)\.", ""),
    ("other-copies", r"(?:[Aa]lia|[Aa]liud|[Ee]adem) exempl\.?(?: Ο΄\.)?", ""),
    ("all", r"(?:%s[Οο]ι π|Π)αντες(?! οι λοιποι)" % _Q, "·"),
    ("the-rest", r"(?:Παντες )?(?:%s[Οο]ι )?[Λλ]οιποι(?: παντες| ερμηνευται)?" % _Q, "·"),
    ("anonymous", r"%s(?:Αλλο[ςι]|Ετερος|[Οο]ι (?:αλλοι|ετεροι)(?: ερμηνευται)?)" % _Q, "·"),
    ("hebrew", r"%s[Οο] (?:δε )?%sΕβραιος" % (_Q, _Q), "·"),
    ("syrian", r"%s[Οο] (?:δε )?Συρος" % _Q, "·"),
    ("josephus", r"%sΙωσηπος" % _Q, "·"),
    ("origen", r"%sΩριγενης" % _Q, "·"),
    ("samaritan", r"[Ττ]ο Σαμαρειτικον", "·"),
    ("hebrew-text", r"[Ττ]ο %sΕβραικον" % _Q, "·"),
    ("double-reading", r"Διπλη \(?γραφη\)?", "·"),
)]
IDENTIFIERS = tuple(dict.fromkeys(i for i, _, _ in _LABELS)) + ("uncertain", "unlabeled")

_END = re.compile(r"(?: (?:εχει|φησιν?|λεγει|ουτως εχει))?[\uE000-\uF8FF]*\s?[·:]")
_JOIN = re.compile(r"[\s,\uE000-\uF8FF]*(?:και\s+(?:ο\s+(?=[ΑΣΘ]\.))?)?")
_LAST = {"other-copies", "scholion"}  # what follows these is their text, or a new name
_DOUBT = re.compile(r"\s*\((?:fort\.|s\.|potius)\s+")
_EDITION = re.compile(r"\s*\((juxta ed\.[^()]*)\)")
_QUERY = re.compile(r"\s*\(\?\)")
_ALITER = re.compile(r"[Aa]liter:[\s\uE000-\uF8FF]*")
_SIGN = re.compile(r"\(?([※÷]+)\)?\s*")
_ALIA = re.compile(r"alia,\s*")
_BOUNDARY = set(".;·…_)]|:?!‥" + CLOSE)


def plain(text):
    """The text without accents or breathings, letter for letter as long as the original."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in text)


def is_mark(c):
    return "\uE000" <= c <= "\uF8FF"


class Splitter:
    def __init__(self, text):
        self.s, self.p = text, plain(text)
        self.rows = []

    # ------------------------------------------------------------ names

    def name(self, i, end):
        """One name at i: ((identifier, label, needs an ending), next position), or None."""
        for identifier, pattern, ending in _LABELS:
            m = pattern.match(self.p, i, end)
            if m:
                return (identifier, self.s[i:m.end()], ending), m.end()
        return None

    def names(self, i, end):
        """A run of names at i, as "Ἀ. Σ. (fort. Θ.)" or "Ὁ Ἑβραῖος, Σ.": (names, next position) or None."""
        found, at, good, good_at = [], i, 0, i
        while at < end:
            wrapped = None
            if self.s[at] in "([":
                close = self.s.find(")" if self.s[at] == "(" else "]", at, end)
                inner = self.names(at + 1, close) if close > 0 else None
                if inner and not self.s[inner[1]:close].strip():
                    wrapped = [dict(n, doubt=True, label=self.s[at:close + 1]) for n in inner[0]]
            if wrapped:
                found += wrapped
                at = good_at = close + 1
                good = len(found)
            else:
                got = self.name(at, end)
                if not got:
                    break
                (identifier, label, ending), at = got
                found.append({"translator": identifier, "label": label, "doubt": False, "edition": ""})
                if ending:
                    m = _END.match(self.p, at, end)
                    if m:
                        at = m.end()
                        good, good_at = len(found), at
                        # "Ὁ Σύρος·" closes the run, whatever follows
                        break
                else:
                    good, good_at = len(found), at
            if good == len(found):
                at = good_at = self.remarks(found, at, end)
                if found[-1]["translator"] in _LAST:
                    break
            after = _JOIN.match(self.p, at, end).end()
            if after == at:
                break
            at = after
        return (found[:good], good_at) if good else None

    def skip(self, i, end):
        while i < end and (self.s[i].isspace() or self.s[i] in SIGNS):
            i += 1
        return i

    def remarks(self, found, at, end):
        """What Field adds to a name: "(fort. Ἀ.)", "(s. Ε΄.)", "(?)", "(juxta ed. 2dam)"."""
        while True:
            m = _DOUBT.match(self.s, at, end)
            if m:
                inner, stop = 0, m.end()
                while True:
                    got = self.name(stop, end)
                    if not got:
                        break
                    inner, stop = inner + 1, got[1]
                    while stop < end and self.s[stop].isspace():
                        stop += 1
                if inner and stop < end and self.s[stop] == ")":
                    for n in found[-inner:]:
                        n["doubt"], n["label"] = True, n["label"] + self.s[at:stop + 1]
                    at = stop + 1
                    continue
            m = _QUERY.match(self.s, at, end)
            if m:
                found[-1]["doubt"], found[-1]["label"] = True, found[-1]["label"] + m[0]
                at = m.end()
                continue
            m = _EDITION.match(self.s, at, end)
            if m:
                found[-1]["edition"] = m[1]
                at = m.end()
                continue
            return at

    # ------------------------------------------------------------ text

    def open(self, i, names, kind, inside, sign="", aliter=False, bracketed=False):
        row = {"start": i, "names": names, "kind": kind, "inside": inside, "sign": sign,
               "aliter": aliter, "bracketed": bracketed, "text": [], "marks": []}
        self.rows.append(row)
        return row

    @staticmethod
    def add(rows, characters):
        for row in rows:
            for c in characters if row is not None else ():
                if is_mark(c):
                    row["marks"].append(ord(c) - FIRST_MARK)
                else:
                    row["text"].append(c)

    def level(self, i, end, host=None, bracketed=False):
        """Split s[i:end]. `host` is the reading this stands inside, if any."""
        kind = "variant" if host else "column"
        column = supplied = None
        last = "."  # the character before, footnote marks and spaces apart
        while i < end:
            c = self.s[i]
            if is_mark(c) or c.isspace():
                self.add([column, supplied], c)
                i += 1
                continue
            if last in _BOUNDARY:
                m = _ALITER.match(self.s, i, end)
                if m:
                    got = self.names(m.end(), end)
                    before = column or host
                    names = got[0] if got else before["names"] if before else []
                    column, supplied = self.open(i, names, kind if names else "lead", host, aliter=True, bracketed=bracketed), None
                    self.add([column], [x for x in m[0] if is_mark(x)])
                    i, last = (got[1] if got else m.end()), "."
                    continue
                m = _ALIA.match(self.s, i, end)
                got = ([{"translator": "other-copies", "label": "alia", "doubt": False, "edition": ""}], m.end()) if m else self.names(i, end)
                if got:
                    if m and self.rows and self.rows[-1]["text"][-2:-1] == [";"]:  # "x; alia, y"
                        self.rows[-1]["text"][-2:] = []
                    column, supplied = self.open(i, got[0], kind, host, bracketed=bracketed), None
                    # a scholion may itself begin with a name; that is part of its text
                    i, last = got[1], "" if got[0][-1]["translator"] == "scholion" else "."
                    continue
            m = _SIGN.match(self.s, i, end)
            if m:
                got = self.names(m.end(), end)
                if got:
                    stop = got[1]
                    if m[0].startswith("(") and ")" not in m[0]:  # "(※ Σ. Θ.) text"
                        if stop < end and self.s[stop] == ")":
                            stop += 1
                        else:
                            m = None
                    if m:
                        gone = column is not None and VACAT.fullmatch("".join(column["text"]).strip())
                        supplied = self.open(i, got[0], "supplied", column or host, sign=m[1], bracketed=bracketed)
                        supplied["alone"] = bool(gone) or column is None
                        if not supplied["alone"]:
                            self.add([column], m[1] + " ")
                        i, last = stop, "."
                        continue
            if c in "([":
                close = self.match(i, end)
                if close:
                    start = self.skip(i + 1, close)
                    aliter = _ALITER.match(self.s, start, close)
                    signed = any(x in SIGNS for x in self.s[i + 1:start])
                    named = self.names(start, close)
                    if named and not self.s[named[1]:close].strip():  # "x (Ο΄. Θ.) y": both read y; no reading of its own
                        named = None
                    if signed and self.names(start, close):  # "(※ Θ. x ↙ y)": the names are met on the way
                        self.add([supplied] if supplied and supplied["alone"] else [column, supplied], c)
                        i, last = i + 1, c
                        continue
                    if not signed and (aliter or named):
                        self.level(start, close, column or host, bracketed or c == "[")
                        i = close + 1
                        if i < end and self.s[i] in ".,;·" and column and column["text"] and column["text"][-1].isspace():
                            column["text"].pop()
                        last = ")"
                        continue
                    if column is None and supplied is None:
                        column = self.open(i, [], "lead", host, bracketed=bracketed)
                    for x in self.s[i:close + 1]:
                        self.add([supplied] if supplied and supplied["alone"] else [column, supplied], x)
                    i, last = close + 1, ")"
                    if supplied and not supplied["alone"] and self.s[i - 2] == CLOSE:
                        supplied = None
                    continue
            if column is None and supplied is None:
                column = self.open(i, [], "lead", host, bracketed=bracketed)
            if supplied and supplied["alone"]:
                self.add([supplied], c)
            else:
                self.add([column, supplied], c)
                if c == CLOSE:
                    supplied = None
            last = c
            i += 1

    def match(self, i, end):
        """Where the bracket at i closes, or None."""
        pair, depth = {"(": ")", "[": "]"}[self.s[i]], 0
        for j in range(i, end):
            depth += (self.s[j] == self.s[i]) - (self.s[j] == pair)
            if not depth:
                return j
        return None


def tidy(row):
    text = re.sub(r"\s+", " ", "".join(row["text"])).strip()
    if row["kind"] == "supplied":
        text = re.sub(r"\s*\(?%s\)?\s*[.,;·]?$" % CLOSE, "", text) if text.count(CLOSE) == 1 else text
    return text


def split(text):
    """The readings of an entry whose footnote marks are private characters (see mark_notes).

    Each is a dict: names, kind, inside (the place of the reading around it, or None), sign, aliter,
    bracketed, text, marks (numbers of its footnote marks)."""
    work = Splitter(text)
    work.level(0, len(text))
    out = []
    for row in work.rows:
        row["text"] = tidy(row)
    keep = [r for r in work.rows if r["text"] or r["names"] or r["marks"]]
    place = {id(r): n for n, r in enumerate(keep)}
    for row in keep:
        inside = row["inside"]
        out.append({k: row[k] for k in ("names", "kind", "sign", "aliter", "bracketed", "text", "marks")})
        out[-1]["inside"] = place.get(id(inside)) if inside else None
    return out


def mark_notes(text, first=0):
    """(text with "^12" as private characters, the numbers behind them)."""
    numbers = []

    def one(m):
        numbers.append(int(m[1]))
        return chr(FIRST_MARK + first + len(numbers) - 1)
    return re.sub(r"\^(\d+)", one, text), numbers
