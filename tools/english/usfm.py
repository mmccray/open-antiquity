"""Read USFM into verses, and keep every character of it. Standard library only.

The file is cut into pieces whose text, put end to end, is the file again. Beside them stand each
verse's plain words, and what belongs to a place in them: notes, lines and marked words.
Places are counted in Unicode code points from 0.
"""
import re

BOOK_MARKERS = ("id", "ide", "h", "toc1", "toc2", "toc3", "mt1", "mt2")
HEADINGS = ("ms", "s1", "s2", "r", "qa")
PARAGRAPHS = ("p", "lf", "pc", "q1", "q2", "qr", "li1", "li2", "d")
SPANS = ("add", "nd", "wj", "tl", "fv", "fqa")
TOKEN = re.compile(r"\\(\+?)([a-z]+\d?)(\*?)")
# Strong's numbers that an edition ties to its words: \w word|strong="H7225"\w*
WORD_TAG = re.compile(r"\\(\+?)w ([^\\|]*)\|[^\\]*\\\1w\*")


class UsfmError(ValueError):
    pass


def without_word_tags(text):
    """The file with every tagged word in its place and the tags gone. Nothing else changes."""
    out = WORD_TAG.sub(lambda m: m.group(2), text)
    if re.search(r"\\\+?w[ *]", out):
        raise UsfmError("a word tag in a form not known: %r" % out[max(0, out.index("\\w") - 40):][:120] if "\\w" in out else "a word tag")
    return out


class Line:
    """Plain words as they are gathered, with what stands at a place in them."""

    def __init__(self):
        self.text, self.spans, self.notes, self.lines, self.open = "", [], [], [], {}

    def add(self, s):
        self.text += s

    def begin(self, name):
        if name in self.open:
            raise UsfmError("\\%s inside itself" % name)
        self.open[name] = len(self.text)

    def end(self, name):
        if name not in self.open:
            raise UsfmError("\\%s* without its beginning" % name)
        self.spans.append((self.open.pop(name), len(self.text), name))

    def finish(self):
        if self.open:
            raise UsfmError("not closed: %s" % ", ".join(self.open))
        return tidy(self)


def tidy(line):
    """Runs of blanks become one, and none is left at the ends; every place moves with its words."""
    out, at = [], []
    for ch in line.text:
        at.append(len(out))
        if ch in " \t\n":
            if out and out[-1] != " ":
                out.append(" ")
        else:
            out.append(ch)
    at.append(len(out))
    if out and out[-1] == " ":
        out.pop()
    end = len(out)
    text = "".join(out)

    def place(i):
        return min(at[i], end)
    line.text = text
    spans = []
    for a, b, name in line.spans:
        a, b = place(a), place(b)
        while a < b and text[a] == " ":
            a += 1
        while b > a and text[b - 1] == " ":
            b -= 1
        if a < b:
            spans.append((a, b, name))
    line.spans = sorted(spans)
    line.notes = [(note_place(text, place(a)), *rest) for a, *rest in line.notes]
    line.lines = [(line_place(text, place(a)), name) for a, name in line.lines]
    return line


def note_place(text, a):
    """A note stands after its word, not after the blank that follows it."""
    return a - 1 if a and text[a - 1] == " " else a


def line_place(text, a):
    return a + 1 if a < len(text) and text[a] == " " else a


def plain(content):
    """The words of a note, a heading or a title, without marks. Notes within are left out."""
    line = Line()
    inline(content, line, notes=False)
    return line.finish().text


def inline(content, line, notes=True):
    """Marked text of a verse or heading. A note goes to line.notes as (place, caller, reference, words, usfm)."""
    i = 0
    while i < len(content):
        m = TOKEN.search(content, i)
        if not m:
            line.add(content[i:])
            return
        line.add(content[i:m.start()])
        nested, name, close = m.groups()
        i = m.end()
        if not close:
            if i < len(content) and content[i] in " \n":
                i += 1  # one blank belongs to the marker
            elif i < len(content):
                raise UsfmError("no blank after \\%s" % name)
        if name == "f" and not close:
            end = content.find("\\f*", i)
            if end < 0:
                raise UsfmError("a note without its end")
            if notes:
                line.notes.append((len(line.text), *note(content[i:end]), content[m.start():end + 3]))
            i = end + 3
        elif name == "ref" and not close:
            end = content.index("\\ref*", i)
            line.add(content[i:end].split("|", 1)[0])
            i = end + 5
        elif name in SPANS:
            (line.end if close else line.begin)(name)
        elif name in ("fr", "ft") and not close:
            pass
        else:
            raise UsfmError("\\%s%s is not known inside a line" % (name, close))


def note(body):
    """(caller, reference, words) of what stands between \\f and \\f*."""
    m = re.match(r"(\S+) \\fr (\S+) ?(.*)$", body, re.S)
    if not m:
        raise UsfmError("a note in a form not known: %r" % body[:80])
    # \fqa and \ft begin a style and end the one before; neither has an end of its own.
    words = re.sub(r"\\(fqa|ft|fv\*?) ?", "", m.group(3))
    return m.group(1), m.group(2), plain(words)


class Book:
    def __init__(self, code):
        self.code, self.names = code, {}
        self.pieces = []    # (chapter, verse, marker, usfm): in order, the whole file
        self.verses = {}    # (chapter, verse) -> Line
        self.headings = []  # (piece, chapter, verse, place, marker, words, notes): place None before a verse, else inside it


def parse(text):
    """One book. Fails on anything it does not know, rather than pass over it."""
    book, chapter, verse, line, waiting = None, 0, 0, None, []
    # A piece begins at a marker that opens a line, and at every verse.
    cuts = sorted({0, *(m.start() for m in re.finditer(r"^\\[a-z]+\d?", text, re.M)), *(m.start() for m in re.finditer(r"\\v \d", text)), len(text)})
    after_part, marker_now = False, ""
    for start, end in zip(cuts, cuts[1:]):
        usfm = text[start:end]
        m = re.match(r"\\([a-z]+\d?)", usfm)
        if not m:
            raise UsfmError("text before the first marker")
        marker, content = m.group(1), usfm[m.end():]
        if marker == "id":
            book = Book(content.split()[0])
        if book is None:
            raise UsfmError("no \\id")
        if marker in BOOK_MARKERS:
            book.names[marker] = plain(content[1:])
        elif marker == "c":
            chapter, verse, line, waiting = int(content), 0, None, []
        elif marker == "b":
            if content.strip():
                raise UsfmError("words after \\b")
            waiting.append("b")
        elif marker in HEADINGS or marker == "d" and after_part:
            head = Line()
            inline(content[1:], head)
            head.finish()
            book.headings.append((len(book.pieces), chapter, verse, len(line.text) if line else None, marker, head.text, head.notes))
        elif marker in PARAGRAPHS:
            waiting.append(marker)
            if content.strip():
                if line is None:
                    if marker != "d":
                        raise UsfmError("%s %d: words before the first verse" % (book.code, chapter))
                    # A title that stands before verse 1 belongs to verse 1.
                    line = book.verses[(chapter, 1)] = Line()
                    line.before = True
                open_lines(line, waiting)
                inline(content[1:], line)
        elif marker == "v":
            m = re.match(r" (\d+) ?", content)
            number = int(m.group(1))
            if number == 1 and line is not None and verse == 0:
                line.before = False
            elif (chapter, number) in book.verses or number <= verse:
                raise UsfmError("%s %d:%d comes twice or out of order" % (book.code, chapter, number))
            else:
                line = book.verses[(chapter, number)] = Line()
            verse = number
            open_lines(line, waiting)
            inline(content[m.end():], line)
        else:
            raise UsfmError("\\%s is not known at the beginning of a line" % marker)
        if marker != "b":
            after_part = marker == "ms"
        book.pieces.append((chapter, verse, marker, usfm))
    fix_headings(book)
    for v in book.verses.values():
        v.finish()
    if "".join(p[3] for p in book.pieces) != text:
        raise UsfmError("%s: the pieces are not the file" % book.code)
    return book


def open_lines(line, waiting):
    if waiting and line.text and line.text[-1] not in " \n":
        line.add(" ")
    for name in waiting:
        line.lines.append((len(line.text), name))
    waiting.clear()


def fix_headings(book):
    """A heading inside a verse has its place in the verse's tidied words; one after its last word is before the next verse."""
    order = sorted(book.verses)
    out = []
    for piece, chapter, verse, place, marker, words, notes in book.headings:
        if place is not None:
            rest = book.verses[(chapter, verse)].text[place:].strip()
            if rest:
                place = len(tidy_text(book.verses[(chapter, verse)].text[:place]))
                out.append((piece, chapter, verse, place, marker, words, notes))
                continue
        later = [k for k in order if k > (chapter, verse)]
        if later:
            out.append((piece, *later[0], 0, marker, words, notes))
        else:
            out.append((piece, chapter, verse, len(tidy_text(book.verses[(chapter, verse)].text)), marker, words, notes))
    book.headings = out


def tidy_text(text):
    return " ".join(text.split(" ")).strip() if "  " not in text else re.sub(r"[ \t\n]+", " ", text).strip()
