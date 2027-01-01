"""The data integrity reader and derivation of the gazetteer (registry.json, "modules"). The same file is in Miqra and in open-antiquity.

Two forms hold the same things: the packs of a maps release (ZIPs of JSON tables) and the tables that the app carries. What OpenBible.info and
STEPBible state is derived here from their own files: every place, its other ids, its English names, the verses that name it and by how many
translations, and the verse numbers of the editions. What the compiler works out (points, the other names, words) is taken from the approved
pack once each record is proved against the sources. This calls none of the compiler's code."""
import csv
import json
import math
import re
import sqlite3
import unicodedata
import zipfile
from collections import defaultdict
from contextlib import closing
from functools import cached_property
from pathlib import Path

import readers
from gate import exact

LEFT_OUT = "places-without-verse"     # the allowlist's entry
CREDIT = ("title", "url", "version", "attribution", "changes")
SYSTEMS = {"pleiades": "s2428ed", "wikidata": "s7cc8b2"}


def tenths(share):
    return str(round(share * 10))


def reference(text):
    return " ".join(text) if isinstance(text, list) else text or ""


# -- The two readers ------------------------------------------------------------------------

@readers.reader("gazetteer")
def pack(path):
    """A ZIP of a maps release."""
    with zipfile.ZipFile(path) as z:
        held = {n: json.loads(z.read(n)) for n in z.namelist() if n.endswith(".json")}
    about = held.pop("pack.json")
    yield "pack", about["pack"]["id"], {"license": about["pack"]["license"], "kind": about["pack"]["kind"]}, True, {k: exact(about["pack"][k]) for k in ("title", "attribution", "changes")}
    for name, s in about["sources"].items():
        yield "credit", name, {"license": s["license"]}, True, {k: exact(s[k]) for k in CREDIT}
    for name, table in held.items():
        for r in table["rows"]:
            yield from ROWS[table["table"]](r)


def place_row(r):
    ids = r["external_ids"]
    if "openbible" in ids:
        yield "place", r["id"], {}, True, {"openbible": ids["openbible"]}
    else:
        yield "unlisted", r["id"], {"source": r["source_id"]}, True, {}
    for system in sorted(set(ids) - {"openbible", "tipnr"}):
        yield "also", f"{r['id']}/{system}", {"system": system}, True, {"ids": " ".join(ids[system])}
    if ids.get("tipnr"):
        yield "joined", r["id"], {}, True, {"tipnr": " ".join(ids["tipnr"])}
    others = [{"name": a["name"], "at": f"{a['lat']},{a['lon']}", "source": a["source_id"]} for a in r.get("alternatives", ())]
    yield site(r["id"], r["kind"], r["location_certainty"], r["source_id"], r["lat"], r["lon"], r.get("site", ""), others)


def site(place, kind, certainty, source, lat, lon, name, others):
    return ("site", place, {"kind": kind, "certainty": certainty, "source": source}, True,
            {"at": "" if lat in (None, "") else f"{lat},{lon}", "name": exact(name), "others": json.dumps(others, ensure_ascii=False, sort_keys=True)})


def name_row(r):
    stream = "english" if r["edition"] == "openbible" else "name"
    yield (stream, f"{r['place_id']}/{r['edition']}/{r['language']}/{exact(r['name'])}",
           {"edition": r["edition"], "language": r["language"], "preferred": "yes" if r["is_preferred"] else "no",
            **({"source": r["source_id"]} if "source_id" in r else {})}, True, {"where": r["source_ref"]})


def link_row(r):
    if "edition" in r:
        yield ("word", f"{r['verse']}/{r['edition']}/{r['place_id']}/{r['token_start']}-{r['token_end']}",
               {"edition": r["edition"], "tenths": tenths(r["confidence"]), "source": r["source_id"]}, True, {})
    else:
        yield ("verse" if r["source_id"] == "openbible" else "unlisted-verse", f"{r['verse']}/{r['place_id']}",
               {"tenths": tenths(r["confidence"]), "source": r["source_id"]}, True, {})


def number_row(r):
    yield "numbering", f"{r['canonical_ref']}/{r['edition']}", {"edition": r["edition"]}, True, {"there": reference(r["edition_ref"])}


ROWS = {"place": place_row, "place_name": name_row, "verse_place": link_row, "versification": number_row}


@readers.reader("gazetteer-tables")
def tables(folder):
    """data/atlas/gazetteer/, by the verse numbers of the reader's text."""
    held = {}
    for path in sorted(Path(folder).glob("*.tsv")):
        head, *lines = path.read_text(encoding="utf-8").splitlines()
        licence = re.search(r"\. (CC [^;]*);", head)
        yield "table", path.stem, {"license": licence[1] if licence else ""}, True, {"heading": exact(head)}
        held[path.stem] = [line.split("\t") for line in lines]
    own = {place for place, language, edition, *_ in held["names"] if (language, edition) == ("eng", "tipnr")}      # which only STEPBible has
    for id, kind, lat, lon, certainty, english, name, others in held["places"]:
        yield "unlisted" if id in own else "place", id, {}, True, {"english": exact(english)}
        yield site(id, kind, certainty, "", lat, lon, name, [dict(zip(("name", "at"), o.rsplit("@", 1))) for o in others.split("|") if o])
    for table in ("names", "names-mam", "names-septuagint"):
        for place, language, edition, first, name, where in held[table]:
            yield from name_row({"place_id": place, "language": language, "edition": edition, "is_preferred": {"1": True, "0": False}[first], "name": name, "source_ref": where})
    for verse, said in held["verses"]:
        for one in said.split(" "):
            place, n = one.split(":")
            yield "said", f"{verse}/{place}", {"tenths": n}, True, {}
    for table, edition in (("words", "mam"), ("words-greek", "sblgnt")):
        for verse, said in held[table]:
            for one in said.split(" "):
                place, span = one.split(":")
                first, _, last = span.partition("-")
                yield "word", f"{verse}/{edition}/{place}/{first}-{last or first}", {"edition": edition}, True, {}
    for old, place in held["aliases"]:
        yield "alias", exact(old), {}, True, {"place": place}


# -- The sources ------------------------------------------------------------------------------

CODES = ("GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SNG ISA JER LAM EZK DAN HOS JOL AMO OBA JON MIC NAM "
         "HAB ZEP HAG ZEC MAL MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV").split()
NAMES = ("Gen Exod Lev Num Deut Josh Judg Ruth 1Sam 2Sam 1Kgs 2Kgs 1Chr 2Chr Ezra Neh Esth Job Ps Prov Eccl Song Isa Jer Lam Ezek Dan Hos Joel Amos Obad "
         "Jonah Mic Nah Hab Zeph Hag Zech Mal Matt Mark Luke John Acts Rom 1Cor 2Cor Gal Eph Phil Col 1Thess 2Thess 1Tim 2Tim Titus Phlm Heb Jas "
         "1Pet 2Pet 1John 2John 3John Jude Rev").split()
CODE = dict(zip(NAMES, CODES))
NAME = dict(zip(CODES, NAMES))
AREAS = {"settlement": "settlement|district in settlement", "region": "region|natural area|people group|island|forest|valley|field",
         "water": "river|body of water|spring|wadi|well|pool|canal|ford", "mountain": "mountain|hill|mountain range|mountain ridge|mountain pass|cliff|promontory|rock",
         "site": "campsite|gate|tree|structure|altar|hall|room|fortification|stone heap|road|garden|mine"}
KIND = {t: kind for kind, types in AREAS.items() for t in types.split("|")}


def letters(text):
    """Hebrew or Greek by its letters and vowels: no stress marks, spaces, joiners or capitals."""
    return "".join(c for c in unicodedata.normalize("NFD", text.replace("\u034f", "")).lower() if unicodedata.category(c)[0] == "L" or "\u05b0" <= c <= "\u05bc" or c in "\u05c1\u05c2\u05c7")


def number(strong):
    found = re.search(r"\d+", strong or "")
    return int(found[0]) if found else None


def osm(row):
    by = row.get("coordinates_source")
    return not by or "osm" in json.dumps(by).lower() or "openstreetmap" in json.dumps(by).lower() or row.get("geometry") != "point" and row.get("geometry_credit") == "osm"


class Sources:
    """The pinned files of docs/atlas-pack/gazetteer.json, in one folder."""

    def __init__(self, folder, derive):
        self.folder, self.derive = Path(folder), derive

    def lines(self, name):
        return (self.folder / name).read_text(encoding="utf-8-sig").split("\n")

    @cached_property
    def ancient(self):
        rows = [json.loads(x) for x in self.lines("openbible/ancient.jsonl") if x]
        for r in rows:
            r["shares"] = {v["osis"]: len(v.get("translations") or ()) / 10 for v in r.get("verses", ())}
            r["named"] = {v: s for v, s in r["shares"].items() if s}
            r["title"] = re.sub(r" \d+$", "", r["friendly_id"])
        return rows

    @cached_property
    def places(self):
        return {r["url_slug"]: r for r in self.ancient if r["named"]}

    @cached_property
    def modern(self):
        return {r["id"]: r for r in (json.loads(x) for x in self.lines("openbible/modern.jsonl") if x)}

    @cached_property
    def tipnr(self):
        """{its id: {place, forms: [(number, {names}, {verses})]}}"""
        out, kind, here = {}, "", None
        for line in self.lines("stepbible/tipnr.txt"):
            cells = line.split("\t")
            if line.startswith("$="):
                kind, here = re.sub(r"^\$=+\s*", "", cells[0]), None
            elif re.match(r"[^\s–@][^\t]*@[^\t]*=", line) and kind and here is None:
                here = out[cells[0].split("=")[0]] = {"place": kind.startswith("PLACE"), "forms": []}
            elif line.startswith("–") and here is not None and len(cells) > 4 and (m := re.match(r"\s*([HG]\d+)[^«]*«[^=]*=(.*)", cells[2])):
                here["forms"].append((m[1], {letters(n) for n in m[2].split(",")}, self.cited(cells[4])))
        return out

    def cited(self, text):
        return {f"{NAME[m[0].upper()]}.{int(m[1])}.{max(1, int(m[2]))}" for m in re.findall(r"\b([1-3]?[A-Za-z]{2,3})\.(\d+)\.(\d+)", text) if m[0].upper() in NAME}

    @cached_property
    def numbered(self):
        """({verse: where the Hebrew text has it}, {verses of the New Testament}), by STEPBible's tagged texts."""
        hebrew, greek = defaultdict(list), set()
        for path in sorted(self.folder.glob("stepbible/ta*.txt")):
            for line in self.lines(path.relative_to(self.folder)):
                m = re.match(r"([1-3A-Za-z]{3})\.(\d+)\.(\d+)[a-z]?(?:\((\d+)\.(\d+)\))?[#\t{\[]", line)
                if not m or m[1].upper() not in NAME:
                    continue
                verse = f"{NAME[m[1].upper()]}.{int(m[2])}.{max(1, int(m[3]))}"
                if CODES.index(m[1].upper()) >= 39:
                    greek.add(verse)
                    continue
                there = (int(m[4] or m[2]), int(m[5] or m[3]))
                if there not in hebrew[verse]:
                    hebrew[verse].append(there)
        return dict(hebrew), greek

    def key(self, verse):
        """The number of a verse of the printed Hebrew, or of the New Testament, in the reader's text."""
        book, chapter, n = verse.split(".")
        return self.derive.reader_verse(self.derive.BOOK[CODE[book]], int(chapter), int(n))

    @cached_property
    def keys(self):
        """{verse: where the reader's text has it}"""
        hebrew, greek = self.numbered
        return {**{v: list(dict.fromkeys(self.key(f"{v.split('.')[0]}.{c}.{n}") for c, n in theres)) for v, theres in hebrew.items()}, **{v: [self.key(v)] for v in greek}}

    def table(self, name):
        with open(self.folder / name, encoding="utf-8", newline="") as f:
            yield from csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)

    @cached_property
    def westminster(self):
        """{verse of the printed Hebrew: [({Strong's numbers}, text)]}: a word is what stands between spaces."""
        out, last = defaultdict(list), (None, None)
        for r in self.table("macula/macula-hebrew.tsv"):
            code, chapter, verse, n = re.match(r"(\w{3}) (\d+):(\d+)!(\d+)", r["ref"]).groups()
            here = f"{NAME[code]}.{chapter}.{verse}"
            if last[0] != (here, n) and not (last[0] and last[0][0] == here and "־" in last[1]):
                out[here].append((set(), []))
            out[here][-1][0].add(number(r["strongnumberx"]))
            out[here][-1][1].append(r["text"])
            last = (here, n), r["after"]
        return {v: [(numbers, "".join(text)) for numbers, text in ws] for v, ws in out.items()}

    @cached_property
    def greek(self):
        out = defaultdict(list)
        for r in self.table("macula/macula-greek-SBLGNT.tsv"):
            code, chapter, verse = re.match(r"(\w{3}) (\d+):(\d+)!", r["ref"]).groups()
            out[f"{NAME[code]}.{chapter}.{verse}"].append(({number(r["strong"])}, r["text"], r["lemma"]))
        return out

    @cached_property
    def mam(self):
        """{the reader's verse: [({Strong's numbers}, text)]}"""
        with closing(sqlite3.connect(f"{(self.folder / 'miqra/miqra-mam.sqlite').resolve().as_uri()}?immutable=1", uri=True)) as db:
            rows = db.execute("SELECT book_id, chapter, verse_num, text, analysis FROM verses").fetchall()
        return {(b - 1) * 1_000_000 + c * 1000 + v: [({number(p.split("\t")[2]) for p in tags.split("|") if p.count("\t") > 2}, word) for word, tags in zip(text.split(" "), analysis.split("\n"))]
                for b, c, v, text, analysis in rows}

    @cached_property
    def rahlfs(self):
        """{book and chapter of the Greek: the letters of every word there, and of its headword}"""
        out = defaultdict(set)
        with closing(sqlite3.connect(f"{(self.folder / 'miqra/lxx.sqlite').resolve().as_uri()}?immutable=1", uri=True)) as db:
            lemma = dict(db.execute("SELECT id, lemma FROM lemma"))
            for book, ref, words in db.execute("SELECT book_id, ref, words FROM lxx"):
                for chapter in set(re.findall(r"(\d+):", ref)):
                    for line in words.split("\n") if words else ():
                        text, head, _ = line.split("\t")
                        out[self.derive.OSIS[book - 1], int(chapter)] |= {letters(text), letters(lemma[int(head)])}
        return out

    @cached_property
    def wikidata(self):
        out = set()
        for path in self.folder.glob("wikidata/*.json"):
            for entity in json.loads(path.read_text(encoding="utf-8"))["entities"].values():
                for claim in entity["claims"].get("P625", ()):
                    if at := claim["mainsnak"].get("datavalue", {}).get("value"):
                        out.add((round(at["latitude"], 5), round(at["longitude"], 5)))
        return out

    @cached_property
    def openbible(self):
        """Its points that are not OpenStreetMap's."""
        out = set()
        for r in self.modern.values():
            if "lonlat" in r and not osm(r):
                lon, lat = map(float, r["lonlat"].split(","))
                out.add((round(lat, 5), round(lon, 5)))
        return out

    @cached_property
    def rivers(self):
        out = []
        for path in self.folder.glob("natural-earth/*.geojson"):
            for f in json.loads(path.read_text(encoding="utf-8"))["features"]:
                g = f["geometry"] or {"type": "LineString", "coordinates": []}
                out += g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
        return out

    def on_a_river(self, lat, lon):
        for line in self.rivers:
            for (x1, y1, *_), (x2, y2, *_) in zip(line, line[1:]):
                if min(y1, y2) - .001 < lat < max(y1, y2) + .001 and min(x1, x2) - .001 < lon < max(x1, x2) + .001:
                    dx, dy = x2 - x1, y2 - y1
                    t = max(0, min(1, ((lon - x1) * dx + (lat - y1) * dy) / (dx * dx + dy * dy or 1)))
                    if math.hypot(y1 + t * dy - lat, x1 + t * dx - lon) < .0001:
                        return True
        return False

    def in_a_tile(self, lat, lon):
        return (self.folder / f"srtm/N{math.floor(lat):02}E{math.floor(lon):03}.SRTMGL1.hgt.zip").is_file()

    # -- What a computed record has to stand on ----------------------------------------------------

    def from_source(self, source, at):
        """Whether an open source has this point."""
        has = {"openbible": lambda: at in self.openbible, "wikidata": lambda: at in self.wikidata, "natural-earth": lambda: self.on_a_river(*at), "srtm": lambda: self.in_a_tile(*at)}
        return has[source]() if source else any(f() for f in has.values())

    def sites(self, rows):
        for _, place, labels, _, texts in rows:
            if place not in self.places:
                if labels["certainty"] != "unknown" or texts["at"] or json.loads(texts["others"]):
                    yield f"{place}: STEPBible gives it no point"
                continue
            r = self.places[place]
            scores = {self.modern[i]["friendly_id"]: (a["score"], self.modern[i]) for i, a in r.get("modern_associations", {}).items() if a["score"] > 0}
            doubt = max([w.get("score", {}).get("time_total", 0) for w in r["identifications"] if w.get("id_source") == "special"], default=0)
            best = max([s for s, _ in scores.values()], default=0)
            kinds = {KIND.get(x["type"]) for w in r["identifications"] for x in w["resolutions"]} - {None}
            if labels["kind"] not in (kinds or {"site"}):
                yield f"{place}: {labels['kind']}, and its source has {sorted(kinds)}"
            shown = {o["name"] for o in json.loads(texts["others"])}
            every = [(o["name"], o["at"], o.get("source", "")) for o in json.loads(texts["others"])]
            if texts["at"]:
                score = scores.get(texts["name"], (0,))[0]
                shown.add(texts["name"])
                every.append((texts["name"], texts["at"], labels["source"]))
                if score != best or score <= doubt or labels["certainty"] != ("certain" if score >= 750 else "probable" if score >= 400 else "uncertain"):
                    yield f"{place}: {labels['certainty']} at {texts['name']}, which its source gives {score} of 1000, the best site {best}, and no place {doubt}"
            elif labels["certainty"] != "unknown" or texts["name"]:
                yield f"{place}: no point, and not said to be unknown"
            elif best > doubt and any(s == best and "lonlat" in m and not osm(m) for s, m in scores.values()):
                yield f"{place}: its source has an open point, and none is given"
            for name, at, source in every:
                if name not in scores:
                    yield f"{place}: {name} is no site of it"
                elif not self.from_source(source, tuple(map(float, at.split(",")))):
                    yield f"{place}: {name}: {source or 'no open source'} has no such point"
            for name, (_, m) in scores.items():
                if "lonlat" in m and not osm(m) and name not in shown:
                    yield f"{place}: {name}, a site with an open point, is left out"

    def unlisted(self, rows):
        for stream, ident, *_ in rows:
            verse, _, place = ident.rpartition("/")
            held = [t for id, t in self.tipnr.items() if t["place"] and re.sub("[^a-z]", "", id.split("@")[0].lower()) in re.sub("[^a-z]", "", place)]
            if place in self.places or not held:
                yield f"{place}: STEPBible has no such place, or OpenBible.info has it"
            elif verse and not any(verse in f[2] for t in held for f in t["forms"]):
                yield f"{ident}: STEPBible does not name the verse"

    def joined(self, rows):
        for _, place, _, _, texts in rows:
            yield from (f"{place}: {id} is no place of STEPBible's" for id in re.findall(r"\S+@\S+", texts["tipnr"]) if not self.tipnr.get(id, {}).get("place"))

    def names(self, rows):
        first = set()
        for _, ident, labels, _, texts in rows:
            place, edition, language, name = ident.split("/", 3)
            where, said = texts["where"], letters(name)
            if labels["preferred"] == "yes":
                if (place, edition, language) in first:
                    yield f"{ident}: two names come first"
                first.add((place, edition, language))
            book, chapter, *_ = re.split(r"[. ]", where) + ["", ""]
            if edition == "tipnr" and language == "eng":
                found = place not in self.places
            elif edition == "tipnr":
                found = any(said in names for _, names, _ in self.tipnr.get(where, {"forms": ()})["forms"])
            elif edition == "wlc":
                found = any(said in "".join(letters(w) for _, w in self.westminster.get(f"{book}.{c}.{v}", ())) for c, v in self.numbered[0].get(where, ()))
            elif edition == "mam":
                # A word written one way and read another stands twice: (written) [read].
                found = any(said in "".join(letters(w) for _, w in self.mam.get(k, ()) if not (read and w[0] == "(")) for k in self.keys.get(where, ()) for read in (True, False))
            elif edition == "sblgnt":
                there = {letters(x) for w in self.greek.get(where, ()) for x in w[1:]}
                found = all(letters(w) in there for w in name.split())
            else:
                found = edition == "rahlfs" and all(letters(w) in self.rahlfs[book, int(chapter)] for w in name.split())
            if not found:
                yield f"{ident}: not in its source at {where}"

    @cached_property
    def numbers(self):
        """{verse: the Strong's numbers that are a place there, by STEPBible}"""
        out = defaultdict(set)
        for t in self.tipnr.values():
            for strong, _, verses in t["forms"] if t["place"] else ():
                for v in verses:
                    out[v].add(number(strong))
        return out

    @cached_property
    def canonical(self):
        """{the reader's verse: the verses it holds}"""
        out = defaultdict(list)
        for verse, keys in self.keys.items():
            for k in keys:
                out[k].append(verse)
        return out

    def words(self, rows):
        for _, ident, *_ in rows:
            where, edition, place, span = ident.split("/")
            first, last = map(int, span.split("-"))
            verses = self.canonical[int(where)] if where.isdigit() else [where]
            named = [v for v in verses if place not in self.places or v in self.places[place]["named"]]
            if edition == "wlc":
                texts = [self.westminster.get(f"{v.split('.')[0]}.{c}.{n}", ()) for v in named for c, n in self.numbered[0][v]]
            elif edition == "mam":
                texts = [self.mam.get(k, ()) for v in named for k in self.keys[v] if not where.isdigit() or k == int(where)]
            else:
                texts = [self.greek.get(v, ()) for v in named]
            places = {n for v in named for n in self.numbers[v]}
            if not named:
                yield f"{ident}: OpenBible.info does not name the place there"
            elif not any(0 <= first <= last < len(t) and all(w[0] & places for w in t[first:last + 1]) for t in texts):
                yield f"{ident}: no word there has a number of a place"

    def said(self, rows):
        """The verses of the reader's text: none that no source names, each with the source's own count, and none left out."""
        held = defaultdict(dict)
        for _, ident, labels, *_ in rows:
            key, place = ident.split("/")
            held[place][int(key)] = labels["tenths"]
            if place in self.places and labels["tenths"] not in {tenths(self.places[place]["named"][v]) for v in self.canonical[int(key)] if v in self.places[place]["named"]}:
                yield f"{ident}: {labels['tenths']} of ten, and its source says otherwise"
        for place, r in self.places.items():
            yield from (f"{place}: {v} is left out" for v in r["named"] if not any(k in held[place] for k in self.keys[v]))

    def aliases(self, rows):
        names = {(c[1], c[5].split(",")[0]) for c in (x.split("\t") for x in self.lines("miqra/names.tsv")) if c[0] == "L" and len(c) > 5}
        titles = {exact(x.split("\t")[0]) for x in self.lines("miqra/places.tsv") if not x.startswith("#")}
        want = {exact(f"{n}@{k}") for n, k in names}
        have = {ident for _, ident, *_ in rows}
        yield from (f"{x}: an id of the app, without its place" for x in sorted(want - have))
        yield from (f"{x}: no id or name of the app" for x in sorted(have - want - titles))


def credited(rows):
    for _, name, labels, _, texts in rows:
        if labels["license"] not in ("CC BY 4.0", "CC BY-SA 4.0", "CC0 1.0", "CC0", "Public domain") or not all(texts.values()):
            yield f"{name}: no open licence, or no credit"


def _derive(where, root, derive, packs):
    s = Sources(where, derive)
    out = {name: derive.Expected() for name in packs}
    app = out.get("gazetteer")

    def state(pack, place, *record):
        """A record of a place that no translation names is not carried, as the allowlist says."""
        if pack in out:
            (out[pack].add if place["named"] else lambda *r: out[pack].drop(LEFT_OUT, *r))(*record)

    for r in s.ancient:
        id = r["url_slug"]
        state("places", r, "place", id, {}, True, {"openbible": r["id"]})
        state("gazetteer", r, "place", id, {}, True, {"english": exact(r["title"])})
        for system, key in SYSTEMS.items():
            link = r.get("linked_data", {}).get(key) or {}
            ids = [] if link.get("modifier") else link.get("ids") or ([link["id"]] if "id" in link else [])
            if ids:
                state("places", r, "also", f"{id}/{system}", {"system": system}, True, {"ids": " ".join(ids)})
        for name in {r["title"], *r.get("translation_name_counts", {})}:
            labels = {"edition": "openbible", "language": "eng", "preferred": "yes" if name == r["title"] else "no"}
            state("place-names", r, "english", f"{id}/openbible/eng/{exact(name)}", {**labels, "source": "openbible"}, True, {"where": r["id"]})
            state("gazetteer", r, "english", f"{id}/openbible/eng/{exact(name)}", labels, True, {"where": r["id"]})
        for verse, share in r["shares"].items():
            state("place-links", r if share else {"named": ()}, "verse", f"{verse}/{id}", {"tenths": tenths(share), "source": "openbible"}, True, {})
    hebrew, greek = s.numbered
    for pack, edition in (("place-links", "wlc"), ("place-links-mam", "mam")):
        for verse, theres in hebrew.items() if pack in out else ():
            book = verse.split(".")[0]
            at = [f"{book}.{c}.{v}" for c, v in theres]
            if edition == "mam":
                at = list(dict.fromkeys(f"{book}.{k // 1000 % 1000}.{k % 1000}" for k in s.keys[verse]))
            if at != [verse]:
                out[pack].add("numbering", f"{verse}/{edition}", {"edition": edition}, True, {"there": " ".join(at)})
    if "place-links" in out:
        # This edition's Acts 19:40 holds what others number 41 as well; the other verses it leaves out.
        for verse in greek - set(s.greek):
            out["place-links"].add("numbering", f"{verse}/sblgnt", {"edition": "sblgnt"}, True, {"there": "Acts.19.40" if verse == "Acts.19.41" else ""})
    proofs = {"pack": credited, "credit": credited, "site": s.sites, "unlisted": s.unlisted, "joined": s.joined, "name": s.names, "word": s.words, "unlisted-verse": s.unlisted}
    streams = {"places": ("unlisted", "joined", "site"), "place-names": ("name",), "place-links": ("unlisted-verse", "word"), "place-names-mam": ("name",), "place-links-mam": ("word",)}
    for pack in out:
        for stream in ("pack", "credit", *streams[pack]) if pack in streams else ():
            out[pack].compute(stream, lambda rows, proof=proofs[stream]: list(proof(rows)))
    if app:
        app.compute("table", lambda rows: list(credited(rows)))
        for stream, proof in (("unlisted", s.unlisted), ("site", s.sites), ("name", s.names), ("word", s.words), ("said", s.said), ("alias", s.aliases)):
            app.compute(stream, lambda rows, proof=proof: list(proof(rows)))
    return out


PACKS = ("places", "place-names", "place-links", "place-names-mam", "place-links-mam")


def register_derivers(derive):
    derive.derives("maps")(lambda where, root: _derive(where, root, derive, PACKS))
    derive.derives("gazetteer")(lambda where, root: _derive(where, root, derive, ("gazetteer",)))
