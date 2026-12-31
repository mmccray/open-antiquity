"""Join two copies of one text word by word, and find a verse's English words in its sentence.
Standard library only; the same input always gives the same answer.
"""
import bisect
import difflib
import re
import unicodedata

MAQAF = "\u05be"
SAME, SPELLING, JOINED = "same", "spelling", "joined"


def hebrew_letters(s):
    """The letters of a word. What stands after its sof pasuq is a sign of a paragraph, not of the word."""
    return "".join(c for c in s.split("\u05c3")[0] if "\u05d0" <= c <= "\u05ea")


def greek_letters(s):
    s = unicodedata.normalize("NFD", s).lower().replace("ς", "σ")
    return "".join(c for c in s if "α" <= c <= "ω")


def alike(a, b):
    """0 the same letters, 1 another spelling of what must be one word, None another word."""
    if a == b:
        return 0
    if not a or not b:
        return None
    # Vowel letters are written or left out: דויד and דוד.
    if a.replace("י", "ו") == b.replace("י", "ו"):
        return 1
    bare = [re.sub("[אהוי]", "", x) for x in (a, b)]
    if bare[0] and bare[0] == bare[1]:
        return 1
    if min(len(a), len(b)) >= 3 and difflib.SequenceMatcher(None, a, b, False).ratio() >= 0.75:
        return 1
    return None


def anchors(a, b, size=3):
    """Pairs of places where a run of `size` words stands once in each, in an order both share."""
    def once(words):
        seen = {}
        for i in range(len(words) - size + 1):
            seen.setdefault(tuple(words[i:i + size]), []).append(i)
        return {k: v[0] for k, v in seen.items() if len(v) == 1}
    here, there = once(a), once(b)
    pairs = sorted((i, there[k]) for k, i in here.items() if k in there)
    # The longest run of pairs that rises on both sides.
    tails, at, back = [], [], []
    for n, (_, j) in enumerate(pairs):
        p = bisect.bisect_left(tails, j)
        if p == len(tails):
            tails.append(j)
            at.append(n)
        else:
            tails[p], at[p] = j, n
        back.append(at[p - 1] if p else None)
    out, n = set(), at[-1] if at else None
    while n is not None:
        i, j = pairs[n]
        out.update((i + d, j + d) for d in range(size))
        n = back[n]
    # Two runs that overlap askew would tie a word twice: such words are left to be joined below.
    left, right = {}, {}
    for i, j in out:
        left.setdefault(i, set()).add(j)
        right.setdefault(j, set()).add(i)
    return sorted((i, j) for i, j in out if len(left[i]) == 1 and len(right[j]) == 1)


def join(a, b):
    """[(i, j, how)]: word i of `a` is word j of `b`. A word may be in more than one pair only where
    one side writes as one what the other writes as two. A word without a like is in none."""
    out, i, j = [], 0, 0
    for p, q in [*anchors(a, b), (len(a), len(b))]:
        if p < i or q < j:
            continue
        out += between(a, b, i, p, j, q)
        if p < len(a):
            out.append((p, q, SAME))
        i, j = p + 1, q + 1
    return out


def between(a, b, i0, i1, j0, j1):
    n, m = i1 - i0, j1 - j0
    if not n or not m:
        return []
    # cost[i][j] of the words from i and j on.
    cost = [[0] * (m + 1) for _ in range(n + 1)]
    step = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m:
                continue
            best = []
            if i < n and j < m:
                like = alike(a[i0 + i], b[j0 + j])
                if like is not None:
                    best.append((like * 4 + cost[i + 1][j + 1], 0, "one", like))
            if i + 1 < n and j < m and a[i0 + i] + a[i0 + i + 1] == b[j0 + j]:
                best.append((1 + cost[i + 2][j + 1], 1, "two-one", 0))
            if i < n and j + 1 < m and a[i0 + i] == b[j0 + j] + b[j0 + j + 1]:
                best.append((1 + cost[i + 1][j + 2], 2, "one-two", 0))
            if i < n:
                best.append((5 + cost[i + 1][j], 3, "skip-a", 0))
            if j < m:
                best.append((5 + cost[i][j + 1], 4, "skip-b", 0))
            cost[i][j], _, what, like = min(best)
            step[i][j] = (what, like)
    out, i, j = [], 0, 0
    while i < n or j < m:
        what, like = step[i][j]
        x, y = i0 + i, j0 + j
        if what == "one":
            out.append((x, y, SPELLING if like else SAME))
            i, j = i + 1, j + 1
        elif what == "two-one":
            out += [(x, y, JOINED), (x + 1, y, JOINED)]
            i, j = i + 2, j + 1
        elif what == "one-two":
            out += [(x, y, JOINED), (x, y + 1, JOINED)]
            i, j = i + 1, j + 2
        elif what == "skip-a":
            i += 1
        else:
            j += 1
    return out


def hebrew_words(text):
    """[(word, part, letters)] of a verse of Miqra: the word's place in the text split at spaces, and in
    it the place of the part among those with letters, split at maqafs. Both from 0."""
    out = []
    for w, token in enumerate(text.split(" ")):
        parts = [hebrew_letters(p) for p in token.split(MAQAF)]
        out += [(w, n, p) for n, p in enumerate(p for p in parts if p)]
    return out


def written_and_read(text):
    """Pairs of what Miqra prints together where a word is written one way and read another, (ketiv) [qere]:
    [((word, part), ...), ((word, part), ...)], each side in order."""
    runs, inside, w, n = [], None, 0, 0
    letters = False
    for c in text + " ":
        if c in " " + MAQAF:
            if letters:
                n += 1
            letters = False
            if c == " ":
                w, n = w + 1, 0
        elif c in "([":
            inside = (c, [])
            runs.append(inside)
        elif c in ")]":
            inside = None
        elif "\u05d0" <= c <= "\u05ea":
            letters = True
            if inside and (w, n) not in inside[1]:
                inside[1].append((w, n))
            elif inside is None:
                runs.append((c, []))  # a word outside parts two runs
    return [(a[1], b[1]) for a, b in zip(runs, runs[1:]) if {a[0], b[0]} == {"(", "["} and a[1] and b[1]]


def greek_words(text):
    return [(w, 0, greek_letters(t)) for w, t in enumerate(text.split(" ")) if greek_letters(t)]


# ---------------------------------------------------------------- the English of a word

NO_ENGLISH = re.compile(r"^(-|(\. ?)*|vvv)$")


def said(cell):
    """The English of a cell of the tables, as the sentence has it: without the brackets around words the
    translators added, and '' for `-` (not translated), `. . .` and `vvv` (its English stands with another word)."""
    words = re.sub(r"<[^>]*>", " ", cell)
    words = re.sub(r"[\[\]{}⧼⧽⇔]", "", words).strip()
    words = re.sub(r"\s+", " ", words).lstrip("( ")
    return "" if NO_ENGLISH.match(words) else words


def spans(sentence, cells):
    """For each cell, in the order of the English, its (from, to) in the sentence, or None; and what of the sentence no
    cell accounts for. Only signs, never letters or digits, may stand between two cells; where that fails the cell has none."""
    out, at, left = [], 0, []
    for n, cell in enumerate(cells):
        words = said(cell)
        core = words.strip(" ,.;:?!()“”‘’—")
        if not core:
            out.append(None)
            continue
        pattern = r"\s*".join(re.escape(x) for x in re.findall(r"\w+|[^\w\s]", core))
        m = re.compile(r"(?<!\w)" + pattern + r"(?!\w)").search(sentence, at)
        if not m or re.search(r"\w", sentence[at:m.start()]) and not later(sentence, cells, n, m):
            out.append(None)
            continue
        if re.search(r"\w", sentence[at:m.start()]):
            left.append(sentence[at:m.start()].strip())
        out.append((m.start(), m.end()))
        at = m.end()
    if re.search(r"\w", sentence[at:]):
        left.append(sentence[at:].strip())
    return out, left


def later(sentence, cells, n, m):
    """Words were passed over to reach m: right only if the next cells follow there."""
    at = m.end()
    for cell in cells[n + 1:n + 3]:
        core = said(cell).strip(" ,.;:?!()“”‘’—")
        if core:
            gap = sentence[at:].find(core)
            if gap < 0 or re.search(r"\w", sentence[at:at + gap]):
                return False
            at += gap + len(core)
    return len(sentence[:m.start()]) > 0
