"""Running text out of TEI XML: whitespace, line ends, hyphens, notes and editorial marks. Standard library only."""
import re
import unicodedata

TEI = "{http://www.tei-c.org/ns/1.0}"
XML = "{http://www.w3.org/XML/1998/namespace}"
HYPHENS = "-\u2010\u00ad"
BREAKS = ("lb", "pb", "cb")
BLOCKS = ("p", "head", "lg", "l", "ab", "quote")
SPANS = {"add": "add", "corr": "corr", "supplied": "supplied", "unclear": "unclear", "del": "del", "surplus": "surplus",
         "head": "head", "l": "verse-line", "quote": "quote", "q": "quote", "foreign": "foreign", "sic": "sic"}
GAP = re.compile(r"\*(?: ?\*){2,}")
BRACKET = re.compile(r"\[[^\[\]]*\]")


def name_of(element):
    return element.tag.replace(TEI, "") if isinstance(element.tag, str) else None


class UnknownElement(ValueError):
    pass


class Flow:
    """One stretch of text: a section, a heading or a note.

    text       NFC, one space for any run of whitespace, "\\n" between paragraphs, headings and verse lines
    marks      page and line numbers and older divisions; `at` counts characters (code points) before the mark
    spans      what the editors did to the words between `start` and `end`
    notes      (offset, element) of each note, which is not part of the text
    lines      offsets at which a line of the printed page starts, as far as the source's own line ends show it
    """

    def __init__(self, note=False):
        self.note = note
        self.out = []
        self.marks, self.spans, self.notes, self.lines = [], [], [], []
        self.hyphens = 0
        self._separator = ""    # what goes before the next character
        self._broken = False    # a line or page ended since the last character
        self._glue = False      # break="no": the word goes on
        self._waiting = []      # (record, key) that need the offset of the next character
        self._line = False

    # ---- building

    def write(self, text):
        for c in unicodedata.normalize("NFC", text or ""):
            if c.isspace() and c != "\u00a0":
                if not self._separator:
                    self._separator = " "
                if c == "\n":
                    self._broken = self._line = True
            else:
                self._put(c)

    def _put(self, c):
        if self.out:
            hyphen = (self._broken and self._separator != "\n" and len(self.out) > 1 and self.out[-1] in HYPHENS
                      and self.out[-2].isalpha() and c.isalpha() and c.islower())
            if hyphen:
                sign = self.out.pop()
                self.hyphens += 1
                self.marks.append({"type": "hyphen", "n": sign, "at": len(self.out)})
            elif self._separator and not self._glue:
                self.out.append(self._separator)
        at = len(self.out)
        for record, key in self._waiting:
            record[key] = at
        if self._line:
            self.lines.append(at)
        self._waiting = []
        self._separator, self._broken, self._glue, self._line = "", False, False, False
        self.out.append(c)

    def block(self):
        if self.out:
            self._separator = "\n"

    def wait(self, record, key):
        record[key] = len(self.out)
        self._waiting.append((record, key))

    def mark(self, element):
        name = name_of(element)
        record = {"type": name}
        for key in ("unit", "n"):
            if element.get(key) is not None:
                record[key] = element.get(key)
        self.wait(record, "at")
        if not (self.note and name == "lb"):
            self.marks.append(record)
        if name in BREAKS:
            self._broken = self._line = True
            if element.get("break") == "no":
                self._glue = True
            elif self.note and name == "lb":
                self.block()
            elif not self._separator:
                self._separator = " "

    def read(self, element):
        """The element's text and children, but not its tail."""
        self.write(element.text)
        previous = None
        for child in element:
            name = name_of(child)
            if name in BREAKS + ("milestone",):
                self.mark(child)
            elif name == "note":
                record = {"element": child}
                self.wait(record, "at")
                self.notes.append(record)
            elif name == "gap":
                record = {"type": "gap", "text": "", "extent": child.get("extent") or child.get("quantity")}
                self.wait(record, "start")
                self.wait(record, "end")
                self.spans.append(record)
            elif name == "sic" and self._replaced(child, previous):
                # The reading before it stands in its place: keep the rejected one beside the text, not in it.
                record = {"type": "sic", "text": plain(child)}
                record["start"] = record["end"] = len(self.out)
                self.spans.append(record)
            elif name in SPANS or name in BLOCKS or name in ("choice", "hi", "said"):
                if name in BLOCKS:
                    self.block()
                record = {"type": SPANS.get(name)}
                self.wait(record, "start")
                self.read(child)
                record["end"] = max(record["start"], len(self.out))
                self._waiting = [w for w in self._waiting if w[0] is not record]
                if record["type"]:
                    self.spans.append(record)
                if name in BLOCKS:
                    self.block()
            elif name is not None:
                raise UnknownElement(name)
            self.write(child.tail)
            previous = child

    def _replaced(self, child, previous):
        """Whether a <sic> stands directly against the reading that replaced it."""
        if previous is not None and not (previous.tail or "").strip():
            return name_of(previous) == "corr"
        return bool(self.out) and not self._separator

    # ---- result

    def result(self):
        text = "".join(self.out)
        spans = list(self.spans)
        for kind, pattern in (("gap", GAP), ("bracketed", BRACKET)):
            for m in pattern.finditer(text):
                spans.append({"type": kind, "start": m.start(), "end": m.end()})
        order = ("type", "start", "end", "text", "extent")
        spans = [{k: s[k] for k in order if s.get(k) is not None} for s in spans]
        spans.sort(key=lambda s: (s["start"], -s["end"], s["type"]))
        marks = [{k: m[k] for k in ("type", "unit", "n", "at") if k in m} for m in self.marks]
        marks.sort(key=lambda m: m["at"])
        return text, marks, spans


def plain(element):
    """All words of an element on one line."""
    return " ".join(unicodedata.normalize("NFC", "".join(element.itertext())).split())
