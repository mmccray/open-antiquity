"""Reads a compiled pack into records (gate.py). One function a kind of pack; README.md says what each stream is.

A reader looks only at the pack. What the pack should hold is said by derive.py, which never looks at it."""
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from gate import exact, words

READERS = {}


def reader(name):
    def keep(function):
        READERS[name] = function
        return function
    return keep


def at(key):
    """Miqra's verse key as book:chapter:verse."""
    return f"{key // 1_000_000}:{key // 1000 % 1000}:{key % 1000}"


def span(first, last):
    return at(first) if first == last else f"{at(first)}-{at(last)}"


class Tables:
    """A pack that is only read."""

    def __init__(self, path):
        self.con = sqlite3.connect(f"{Path(path).resolve().as_uri()}?immutable=1", uri=True)
        self.con.row_factory = sqlite3.Row

    def __call__(self, sql):
        return self.con.execute(sql)

    def names(self):
        return {r[0] for r in self("SELECT name FROM sqlite_master WHERE type = 'table'")}


def records(kind, path):
    """The records of a pack, as its reader sees them."""
    if kind not in READERS:
        raise KeyError(kind)
    if Path(path).is_dir() or Path(path).suffix in (".txt", ".zip", ".jsonl"):
        yield from READERS[kind](Path(path))
        return
    tables = Tables(path)
    with closing(tables.con):
        yield from READERS[kind](tables)


# -- Commentary --------------------------------------------------------------------------

def heading_and_whole(lead, heading, body):
    return {"heading": words(heading), "hebrew": words(lead + heading + body)}


@reader("rashi")
def rashi(t):
    edition = {r["id"]: (r["title"], r["license"]) for r in t("SELECT * FROM edition")}
    books = {r["id"]: r for r in t("SELECT * FROM book")}
    for r in t("SELECT * FROM comment"):
        ident = f"{at(r['id'] // 100)}:{r['id'] % 100}"
        b = books[r["id"] // 100_000_000]
        title, license = edition[b["hebrew_edition"]]
        yield "comment", ident, {"edition": title, "license": license}, True, heading_and_whole(r["lead"], r["heading"], r["body"])
        if r["english"] is not None:
            title, license = edition[b["english_edition"]]
            yield "english", ident, {"edition": title, "license": license}, True, {"english": words((r["english_heading"] or "") + r["english"])}


@reader("rashi-words")
def rashi_words(t):
    for r in t("SELECT * FROM link"):
        yield ("quoted-words", f"{at(r['comment'] // 100)}:{r['comment'] % 100}/{r['segment']}", {"vowels": r["vowels"]}, True,
               {"place": f"{r['first']}.{r['first_part']}-{r['last']}.{r['last_part']}"})


@reader("textual-notes")
def textual_notes(t):
    for r in t("SELECT * FROM note"):
        yield "note", r["id"], {}, True, {"suggestion": words(r["suggestion"]), "remark": words(r["remark"])}
    for r in t("SELECT * FROM note_verse"):
        yield "note-verse", f"{r['note']}@{at(r['verse'])}<{at(r['printed'])}", {}, True, {"words": r["words"]}
    for r in t("SELECT * FROM reading"):
        yield ("reading", f"{r['note']}.{r['place']}", {"rating": r["rating"] or "", "printed": r["rating_text"]}, not r["french"],
               {"reading": words(r["text"]), "literal": words(r["literal"])})
    for r in t("SELECT * FROM reading_factor"):
        yield "factor", f"{r['note']}.{r['reading']}.{r['place']}", {"factor": r["factor"], "printed": r["factor_text"]}, True, {}
    for r in t("SELECT * FROM reading_version"):
        yield "version", f"{r['note']}.{r['reading']}.{r['place']}", {"version": r["version"], "starred": r["starred"]}, True, {}
    for r in t("SELECT * FROM factor"):
        yield "explained", f"factor.{r['number']}", {}, True, {"title": words(r["title"]), "text": words(r["text"])}
    for name in ("ratings", "factors"):
        yield "introduction", name, {}, True, {"text": "".join(words(r[0]) for r in t(f"SELECT text FROM introduction WHERE document = '{name}' ORDER BY place"))}
    for r in t("SELECT * FROM rating"):
        yield "explained", f"rating.{r['letter']}", {}, True, {"title": "", "text": words(r["text"])}


# -- Links between passages ----------------------------------------------------------------

@reader("related-passages")
def related(t):
    source, kind = ({r["id"]: r["name"] for r in t(f"SELECT id, name FROM {x}")} for x in ("source", "type"))
    for r in t("SELECT * FROM link"):
        yield ("link", f"{at(r['verse'])}>{span(r['first'], r['last'])}/{r['type']}.{r['source']}",
               {"type": kind[r["type"]], "source": source[r["source"]]}, True, {"votes": "" if r["votes"] is None else str(r["votes"])})
    for r in t("SELECT * FROM passage"):
        yield "group", f"{r['id']}.{r['member']}/{span(r['first'], r['last'])}", {}, True, {}


@reader("who-is-he")
def referents(t):
    for r in t("SELECT * FROM link"):
        yield "link", f"{r['source'][1:3]}.{r['source']}/{r['kind']}", {"kind": r["kind"], "corpus": r["source"][0]}, True, {"targets": r["targets"]}
    source = {r["id"]: r["source"] for r in t("SELECT id, source FROM link")}
    for r in t("SELECT * FROM reader"):
        s = source[r["link"]]
        yield ("on-the-page", f"{s[1:3]}.{s}/{r['kind']}/{r['seq']}", {"on": r["source"], "to": r["to_pos"]}, True,
               {"place": f"{at(r['verse'])}.{r['word']}.{r['part']}", "target": f"{at(r['to_verse'])}.{r['to_word']}.{r['to_part']}-{r['to_last_word']}.{r['to_last_part']}"})


@reader("parallel-passages")
def parallels(t):
    made = {r["id"]: r for r in t("SELECT * FROM made")}
    names = lambda m: {"source": made[m]["source"], "maker": made[m]["maker"], "method": made[m]["method"], "license": made[m]["license"]}
    ref = {r["id"]: r["ref"] for r in t("SELECT id, ref FROM parallel")}
    for r in t("SELECT * FROM source"):
        yield "source", r["id"], {"license": r["license"]}, True, {"credit": exact(r["credit"])}
    for r in t("SELECT * FROM kind"):
        yield "kind", r["id"], {}, True, {"meaning": exact(r["meaning"])}
    for r in t("SELECT * FROM parallel"):
        yield "parallel", r["ref"], {"kind": r["kind"], **names(r["made"])}, True, {"title": exact(r["title"]), "refs": f"{r['a_ref']}|{r['b_ref']}|{r['a_english']}|{r['b_english']}"}
    for r in t("SELECT * FROM pair"):
        yield "verses", f"{ref[r['parallel']]}/{at(r['a'])}={at(r['b'])}/{made[r['made']]['method']}", names(r["made"]), True, {"words": str(r["words"])}
    for r in t("SELECT * FROM aligned"):
        yield "aligned", f"{ref[r['parallel']]}/{r['a']}={r['b']}", {"sure": r["sure"], **names(r["made"])}, True, {}
    difference = {}
    for r in t("SELECT * FROM difference"):
        difference[r["id"]] = f"{ref[r['parallel']]}#{r['n']}"
        yield "difference", difference[r["id"]], {"class": r["class"], "detail": r["detail"], "sure": r["sure"], **names(r["made"])}, True, {"a": exact(r["a_text"]), "b": exact(r["b_text"])}
    for r in t("SELECT * FROM treats"):
        yield "treats", f"{r['note']}>{difference[r['difference']]}", names(r["made"]), True, {"basis": exact(r["basis"])}
    for r in t("SELECT * FROM variant"):
        yield ("variant", r["ref"], {"kind": r["kind"], "witness": r["witness"], "class": r["class"], "detail": r["detail"], **names(r["made"])}, True,
               {"text": exact(r["text"]), "other": exact(r["other"]), "verse": at(r["verse"])})
    note = {}
    for r in t("SELECT * FROM note"):
        note[r["id"]] = r["ref"]
        yield "note", r["ref"], {"text": r["text"]}, True, {"heading": exact(r["heading"]), "body": exact(r["body"])}
    for r in t("SELECT * FROM note_word"):
        yield "note-word", f"{note[r['note']]}>{r['word']}", {"sure": r["sure"], **names(r["made"])}, True, {}
    for r in t("SELECT * FROM reading"):
        yield "reading", f"{note[r['note']]}.{r['n']}", {"level": r["level"], "sure": r["sure"]}, True, {k: exact(r[k]) for k in ("text", "witnesses", "remark")}
    form = {}
    for r in t("SELECT * FROM spelling_form"):
        form[r["id"]] = r["ref"]
        yield "spelling-form", r["ref"], {"kind": r["kind"], "language": r["language"], **names(r["made"])}, True, {"entry": r["entry"], "usual": exact(r["usual"])}
    for r in t("SELECT * FROM spelling"):
        yield ("spelling", f"{form[r['form']]}/{r['book']}/{exact(r['spelling'])}/{r['reading']}/{r['corpus']}", {"level": r["level"], "corpus": r["corpus"], "period": r["period"], **names(r["made"])}, True,
               {"count": str(r["count"]), "words": r["words"]})


# -- Field guide -----------------------------------------------------------------------------

def guide_words(text):
    """An article's words without its references (they are the stream "mention"), and without the English verse number that may follow one."""
    text = re.sub(r"<r\b[^>]*>[^<]*</r>", "\ue000", text)
    text = re.sub(r"\ue000 [(\[](?:English )?(?:\d+[.:])?\d+[)\];]", "\ue000", text)
    return words(text.replace("\ue000", " "))


@reader("field-guide")
def field_guide(t):
    article = {r["id"]: r["key"].replace(":", "/") for r in t("SELECT id, key FROM article")}
    for r in t("SELECT * FROM article"):
        yield "article", article[r["id"]], {}, True, {"title": words(r["title"]), "above": article.get(r["parent"], "")}
    for r in t("SELECT * FROM section"):
        yield "section", f"{article[r['article']]}#{r['n']}", {"kind": r["kind"]}, True, {"text": guide_words(r["heading"] + "\n" + r["text"])}
        for n, m in enumerate(re.finditer(r"<a k=\"([^\"]+)\"", r["heading"] + "\n" + r["text"]), 1):
            yield "see-also", f"{article[r['article']]}#{r['n']}.{n}", {}, True, {"to": m[1]}
        for n, m in enumerate(re.finditer(r'<r(?: v="(\d+)"(?: to="(\d+)")?)?>', r["heading"] + "\n" + r["text"]), 1):
            yield "mention", f"{article[r['article']]}#{r['n']}.{n}", {"linked": "yes" if m[1] else "no"}, True, {"verse": span(int(m[1]), int(m[2] or m[1])) if m[1] else ""}
    lemma, count = {}, {}
    for r in t("SELECT * FROM lemma ORDER BY id"):
        a = article[r["article"]]
        count[a] = count.get(a, 0) + 1
        lemma[r["id"]] = f"{a}~{count[a]}"
        yield "lemma", lemma[r["id"]], {"language": r["language"], "doubtful": r["doubtful"]}, True, {"lemma": exact(r["lemma"]), "translit": words(r["translit"])}
        yield "phrase", lemma[r["id"]], {"phrase": r["phrase"]}, True, {}
    for r in t("SELECT * FROM ref"):
        yield "reference", f"{lemma[r['lemma']]}@{r['place']:014}", {}, True, {"verse": at(r["verse"]) if r["verse"] is not None else ""}
        yield "dictionary-word", f"{lemma[r['lemma']]}@{r['place']:014}", {"how": r["how"]}, True, {"strongs": r["strongs"] or "", "word": str(r["word"])}
    for r in t("SELECT * FROM word"):
        yield "article-word", f"{article[r['article']]}={r['strongs']}/{exact(r['entry'])}/{r['whole']}", {}, True, {"refs": str(r["refs"])}
    for r in t("SELECT * FROM model"):
        yield "model", f"{r['slug']}={article[r['article']]}", {}, True, {"strongs": r["strongs"], "lemma": exact(r["lemma"])}


# -- Ancient texts ----------------------------------------------------------------------------

@reader("philo")
def philo(t):
    section = {r["id"]: r["key"].replace("urn:cts:greekLit:", "").replace(".1st1K-grc1", "") for r in t("SELECT id, key FROM section")}
    key = lambda s: s.split(".", 1)[1]
    for r in t("SELECT * FROM work"):
        yield "work", key(r["key"]), {}, True, {"title": exact(r["title"])}
    for r in t("SELECT * FROM section"):
        yield "section", key(section[r["id"]]), {}, True, {"text": words(r["text"]), "place": f"{r['rank']}/{r['book']}/{r['label']}"}
    for r in t("SELECT * FROM citation"):
        yield "citation", f"{key(section[r['section']])}>{at(r['verse'])}", {"kind": r["kind"], "confidence": r["confidence"]}, True, {}
    for r in t("SELECT * FROM doubtful"):
        ident = r["key"] or r["sections"]
        yield "doubtful", f"{key(ident)}/{r['said']}/{r['reason'][:24]}", {"kind": r["kind"], "reason": r["reason"]}, False, {"said": exact(r["said"]), "sections": r["sections"]}


@reader("hexapla")
def hexapla(t):
    entry = {}
    for r in t("SELECT * FROM entry"):
        entry[r["id"]] = r["key"]
        yield ("entry", r["key"], {"kind": r["kind"], "placed": "no" if r["verse"] is None else "yes"}, True,
               {"hebrew": exact(r["hebrew"]), "latin": words(r["latin"]), "printed": words(r["printed"]), "field": r["field_ref"]})
    for r in t("SELECT * FROM entry_page"):
        yield "page", f"{entry[r['entry']]}/{r['place']}", {"volume": r["volume"]}, True, {"page": r["page"], "leaf": r["leaf"]}
    reading = {}
    for r in t("SELECT * FROM reading"):
        reading[r["id"]] = r["key"]
        yield ("reading", r["key"], {k: r[k] for k in ("translator", "named", "kind", "sign", "aliter", "bracketed", "edition", "status")} | {"label": exact(r["label"]), "together": exact(r["together"])},
               True, {"text": exact(r["text"])})
    for r in t("SELECT * FROM note"):
        yield "note", r["id"], {}, True, {"latin": exact(r["latin"]), "english": exact(r["english"])}
    for r in t("SELECT * FROM reading_note"):
        yield "reading-note", f"{reading[r['reading']]}/{r['place']}", {}, True, {"note": r["note"]}
    for r in t("SELECT * FROM loose_note"):
        yield "loose-note", r["note"], {"book": r["book"]}, True, {}
    for r in t("SELECT * FROM translator"):
        yield "translator", r["id"], {"name": r["name"]}, True, {"meaning": exact(r["meaning"])}


# -- Word studies --------------------------------------------------------------------------------

@reader("linked")
def linked(t):
    made = {r["id"]: {k: r[k] for k in ("source", "claimant", "maker", "method", "license")} for r in t("SELECT * FROM made")}
    macula, passage, tag, entry, sense = ({r["id"]: r[c] for r in t(f"SELECT * FROM {table}")} for table, c in (
        ("word", "macula"), ("passage", "ref"), ("tag", "ref"), ("entry", "ref"), ("sense", "ref")))
    part, greek = {}, any(r["id"] == "ugg" or r["id"] == "macula-greek" for r in t("SELECT id FROM source"))
    for r in t("SELECT * FROM source"):
        yield "source", r["id"], {"license": r["license"]}, True, {k: exact(r[k]) for k in ("title", "author", "license_url", "url", "version", "credit", "changes")}
    for r in t("SELECT * FROM text"):
        yield "text", r["id"], {"kind": r["kind"], "language": r["language"], "license": r["license"], "source": r["source"]}, True, {"title": exact(r["title"])}
    for r in t("SELECT * FROM word"):
        yield "word", macula[r["id"]], {}, True, {}
        yield "place", macula[r["id"]], {}, True, {"place": f"{at(r['verse'])}.{r['word']}.{r['part']}"}
    verse = {}
    for r in t("SELECT * FROM version"):
        verse[r["text"], r["verse"]] = r["words"].split(" ")
        yield "version", f"{at(r['verse'])}/{r['text']}", {"text": r["text"]}, True, {"words": exact(" ".join(r["words"].split()))}
    for r in t("SELECT * FROM renders"):
        # As the app does it: the verse parted at its spaces, and the words at those places.
        said = [verse[r["text"], r["verse"]][int(n)] for n in r["places"].split(",") if n]
        yield "renders", f"{macula[r['word']]}={r['text']}@{at(r['verse'])}", {"text": r["text"], "sure": r["sure"], **made[r["made"]]}, True, {"words": "/".join(map(words, said))}
    for r in t("SELECT * FROM part"):
        part[r["id"]] = f"{macula[r['word']]}/{exact(r['form'])}"
        yield "part", part[r["id"]], {}, True, {"entry": entry[r["entry"]], "about": r["about"]}
    for r in t("SELECT * FROM entry"):
        yield "entry", r["ref"], {"binyan": r["binyan"], "pos": r["pos"]}, True, {"lemma": exact(r["lemma"]), "strong": r["strong"]}
    for r in t("SELECT * FROM sense"):
        yield "sense", r["ref"], {"source": r["source"]}, True, {"gloss": exact(r["gloss"]), "about": exact(r["about"]), "entry": entry[r["entry"]]}
    for r in t("SELECT * FROM fits"):
        yield "fits", f"{part[r['part']]}>{sense[r['sense']]}", {"sure": r["sure"], **made[r["made"]]}, True, {"quote": words(r["quote"])}
        if sense[r["sense"]].startswith("ubs:"):       # the Greek dictionary's own references, by the verse
            m = part[r["part"]]
            yield "sense-here", f"{100 + int(m[1:3]) - 40}:{int(m[3:6])}:{int(m[6:9])}/{sense[r['sense']][4:]}", {}, True, {}
    for r in t("SELECT * FROM usual"):
        yield "usual", f"{entry[r['entry']]}/{r['side']}/{exact(r['rendering'])}", {"side": r["side"]}, True, {"n": str(r["n"])}
    for r in t("SELECT * FROM passage"):
        said = {"words": words(r["heading"] + "\n" + r["body"])}
        if greek and r["text"] == "utn":
            yield "note", r["ref"], {"text": "utn"}, True, said
        else:
            yield "passage", r["ref"], {"text": r["text"]}, True, said | {"verse": at(r["verse"]) if r["verse"] else "", "parent": passage.get(r["parent"], "")}
    for r in t("SELECT * FROM comments"):
        yield "comments", f"{passage[r['passage']]}>{macula.get(r['word'], 'verse')}", {"sure": r["sure"], **made[r["made"]]}, True, {}
    for r in t("SELECT * FROM cites"):
        m = made[r["made"]]
        yield "names" if m["maker"].startswith("Miqra") else "cites", f"{passage[r['passage']]}>{at(r['verse'])}", {"sure": r["sure"], **m}, True, {}
    for r in t("SELECT * FROM tag"):
        yield "tag", r["ref"], {"kind": r["kind"], "label": r["label"]}, True, {"about": exact(r["about"])}
    for r in t("SELECT * FROM tagged"):
        yield "tagged", f"{macula[r['word']]}>{tag[r['tag']]}", {"tag": tag[r["tag"]], "sure": r["sure"], **made[r["made"]]}, True, {}
    for r in t("SELECT * FROM leads"):
        yield "leads", f"{tag.get(r['tag'], '')}{passage.get(r['passage'], '')}>{passage[r['target']]}", made[r["made"]], True, {}


# -- The texts of the reader -----------------------------------------------------------------------

@reader("nt")
def new_testament(t):
    """`verse` and, in the Greek, `word` are the sources'; `page` and `tags` are how the compiler sets and tags them."""
    greek = next(t("SELECT value FROM meta WHERE key = 'edition'"))[0] == "sblgnt"
    form = {str(r["id"]): (r["parsing"], r["pos"]) for r in t("SELECT * FROM form")}
    for r in t("SELECT * FROM verses"):
        ident = at(r["id"])
        yield "verse", ident, {}, True, {"text": words(r["text"])}
        yield ("page", ident, {"break": r["break_after"], "disputed": r["disputed"], "rubric": r["rubric"]}, True,
               {"text": r["text"], "greek": r["greek"]})
        yield "tags", ident, {}, True, {"analysis": r["analysis"]}
        if greek:
            for n, (word, record) in enumerate(zip(r["text"].split(" "), r["analysis"].split("\n"), strict=True)):
                yield "word", f"{ident}.{n}", {}, True, {"word": words(word), "gloss": exact(record.split("\t")[0])}
    for r in t("SELECT * FROM lemma"):
        yield "lemma", r["id"], {}, True, {k: exact(r[k]) for k in ("lemma", "translit", "gloss", "brief", "lsj")}
    for i, (parsing, pos) in form.items():
        yield "form", i, {"pos": pos}, True, {"parsing": parsing}


# -- Tables -----------------------------------------------------------------------------------

LABELS = {"kind", "certainty", "license", "author", "pack", "why", "sex"}
COLUMNS = {     # tables without a heading of their own
    "names": ("kind", "name", "strongs", "description", "family", "verses", "sex"),
    "places": ("title", "latitude", "longitude", "certainty", "kind", "count", "cards", "otherwise"),
    "basemap": ("kind", "line"),
    "land": ("width", "height", "west", "east", "south", "north", "region", "zoom", "id"),
}


def rows(path):
    """(heading, [cells]) of a table; a line that opens with # is a remark, but for the heading of a model table."""
    lines = Path(path).read_text(encoding="utf-8").split("\n")
    body = [x.split("\t") for x in lines if x and not x.startswith("#")]
    remark = [x[2:].split("\t") for x in lines if x.startswith("# ") and "\t" in x]
    if path.stem in COLUMNS:
        return COLUMNS[path.stem], body
    return (body[0], body[1:]) if body and len(body[0]) == len(body[-1]) and body[0][0] in ("slug", "region", "id") and not remark else ((), body)


@reader("tables")
def tables(folder):
    """Every row of every table of a folder, a stream for each file: a table that is added, or left out, is noticed."""
    for path in sorted(Path(folder).glob("*.tsv")):
        heading, body = rows(path)
        name = lambda n: heading[n] if n < len(heading) else f"column-{n + 1:02}"
        seen = {}
        for cells in body:
            n = seen[cells[0]] = seen.get(cells[0], 0) + 1
            yield (path.stem, f"{cells[0][:60]}/{n}", {name(i): c for i, c in enumerate(cells) if name(i) in LABELS}, True,
                   {name(i): exact(c) for i, c in enumerate(cells) if name(i) not in LABELS})


@reader("rows")
def rows_of_json(folder):
    """A pack in lines of JSON, a stream for each file. A row without a name of its own goes by the verse it leads to."""
    for path in sorted(Path(folder).glob("*.jsonl")):
        for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
            ident = r.get("id") or f"{r['philo_id']}>{r['book']}.{r['chapter']}.{r['verse']}"
            labels = {k: r[k] for k in ("kind", "confidence", "certain", "license", "type", "where") if k in r}
            yield path.stem, ident, labels, True, {"row": exact(json.dumps(r, ensure_ascii=False, sort_keys=True))}
