"""What each pack must hold, worked out from its sources and never from the pack. A person runs this; CI does not.

  python3 -I integrity/derive.py CHANNEL ... --sources SOURCES.json [--packs FOLDER] [--write]

SOURCES.json says where each channel's pinned sources are on this computer. Without --write the two are only
compared, record by record. With it, the channel's expectations and the sums of its allowlist entries are
written; an entry must be in allowlist.json before, with its reason and date. README.md has the mapping of every pack."""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate  # noqa: E402
import gazetteer  # noqa: E402
import readers  # noqa: E402
import english  # noqa: E402
import hebrew_dictionary  # noqa: E402
import peshitta  # noqa: E402
from gate import exact, words  # noqa: E402
from readers import at, guide_words, span  # noqa: E402

DERIVED = {}


class Expected:
    """The records of the sources, and what the allowlist takes from them or puts in their place."""

    def __init__(self):
        self.records, self.removed, self.added, self.computed, self.hides = [], {}, {}, {}, {}

    def add(self, *record):
        self.records.append(record)

    def drop(self, rule, *record):
        self.records.append(record)
        self.removed.setdefault(rule, []).append(record)

    def change(self, rule, before, after):
        self.records.append(before)
        self.removed.setdefault(rule, []).append(before)
        self.added.setdefault(rule, []).append(after)

    def extra(self, rule, *record):
        self.added.setdefault(rule, []).append(record)

    def compute(self, stream, proof, hides=None):
        """A stream that a compiler works out (which printed word a source's word is) and no source states. Its expectation is taken
        from the release that was approved, once `proof` finds nothing in it that does not stand on the sources' own records.
        `hides` names the allowlist's rule for records that the pack holds and does not show."""
        self.computed[stream] = proof
        if hides:
            self.hides[stream] = hides

    def take(self, found):
        """Fills the computed streams from the approved release; what their proofs say against it."""
        out = []
        for stream, proof in self.computed.items():
            here = [r for r in found if r[0] == stream]
            out += [f"{stream}: {why}" for why in proof(here)]
            for r in here:
                if not r[3] and stream in self.hides:
                    self.change(self.hides[stream], (*r[:3], True, r[4]), r)
                else:
                    self.add(*r)
        return out

    def built(self):
        """What the pack must then hold."""
        import collections
        left = collections.Counter(map(plain, self.records))
        for rows in self.removed.values():
            left.subtract(map(plain, rows))
        for rows in self.added.values():
            left.update(map(plain, rows))
        return left


def plain(record):
    stream, ident, labels, shown, texts = record
    return stream, str(ident), tuple(sorted((k, str(v)) for k, v in labels.items())), bool(shown), tuple(sorted(texts.items()))


def as_record(p):
    return p[0], p[1], dict(p[2]), p[3], dict(p[4])


def minus(records, removed):
    gone = {id(r) for rows in removed.values() for r in rows}
    return [r for r in records if id(r) not in gone]


def derives(name):
    def keep(function):
        DERIVED[name] = function
        return function
    return keep


# -- What the derivations share --------------------------------------------------------------

TANAKH = ("GEN EXO LEV NUM DEU JOS JDG 1SA 2SA 1KI 2KI ISA JER EZK HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL "
          "PSA PRO JOB SNG RUT LAM ECC EST DAN EZR NEH 1CH 2CH").split()
ENGLISH_TANAKH = ("GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SNG ISA JER LAM EZK DAN "
                  "HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL").split()
NEW = "MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV".split()
BOOK = {**{c: i for i, c in enumerate(TANAKH)}, **{c: 100 + i for i, c in enumerate(NEW)}}
OSIS = ("Gen Exod Lev Num Deut Josh Judg 1Sam 2Sam 1Kgs 2Kgs Isa Jer Ezek Hos Joel Amos Obad Jonah Mic Nah Hab Zeph Hag Zech Mal "
        "Ps Prov Job Song Ruth Lam Eccl Esth Dan Ezra Neh 1Chr 2Chr").split()


def vid(book, chapter, verse):
    return book * 1_000_000 + chapter * 1000 + verse


def reader_verse(book, chapter, verse):
    """A verse of the printed Hebrew Bibles as the reader's text numbers it. There are two differences: the four short
    commandments are one verse (Exodus 20:13, Deuteronomy 5:17), and Numbers 25:19 is the start of 26:1."""
    for b, c, joined in ((1, 20, 13), (4, 5, 17)):
        if (book, chapter) == (b, c) and verse > joined:
            return vid(b, c, joined if verse <= joined + 3 else verse - 3)
    return vid(3, 26, 1) if (book, chapter, verse) == (3, 25, 19) else vid(book, chapter, verse)


def reader_ref(ref):
    """v:EXO.20.17, or EXO.20.17, as the reader's text numbers it."""
    code, chapter, verse = ref.removeprefix("v:").split(".")
    return reader_verse(BOOK[code], int(chapter), int(verse))


@derives("philo")
def philo(where, root):
    import collections
    import re
    import xml.etree.ElementTree as ET
    e = Expected()
    name = lambda x: x.tag.rsplit("}", 1)[-1] if isinstance(x.tag, str) else ""
    printed, everything, cited = {}, {}, {}

    def running(x, notes):
        """The words of Philo's text: without the notes, and with the source's correction of a slip in place of the slip."""
        out = "" if name(x) == "sic" and not notes else x.text or ""
        for c in x:
            if name(c) == "note" and not notes:
                pass
            elif name(c) == "choice" and not notes:
                out += "".join(running(y, notes) for y in c if name(y) != "sic")
            else:
                out += running(c, notes)
            out += c.tail or ""
        return out

    for path in sorted((where / "data/tlg0018").glob("*/tlg0018.*.xml")):
        root_ = ET.parse(path).getroot()
        work = path.name.split(".")[1]
        title = next(x for x in root_.iter() if name(x) == "title")
        e.add("work", work, {}, True, {"title": exact(re.sub(r"\s+", " ", "".join(title.itertext())).strip())})
        edition = next(x for x in root_.iter() if name(x) == "div" and x.get("type") == "edition")
        everything[work] = re.sub(r"\s+", " ", running(edition, True))
        rank = 0

        def walk(div, way):
            nonlocal rank
            inner = [c for c in div if name(c) == "div"]
            if inner:
                for c in inner:
                    walk(c, [*way, c.get("n")])
                return
            ident = f"{work}:{'.'.join(way)}"
            text = running(div, False)
            printed[ident] = text
            e.add("section", ident, {}, True, {"text": words(html.escape(text, False)), "place": f"{rank}/{way[0] if len(way) > 1 else ''}/{way[-1]}"})
            rank += 1
        walk(edition, [])

    def citation(found):
        for _, ident, labels, _, _ in found:
            cited.setdefault(ident.split(">")[0], collections.Counter())[labels["kind"]] += 1
        return sorted(set(cited) - set(printed))

    def doubtful(found):
        bad = []
        for _, ident, labels, _, texts in found:
            for s in texts["sections"].split("\n"):
                s = s.replace("urn:cts:greekLit:tlg0018.", "").replace(".1st1K-grc1", "")
                if s and s not in printed:
                    bad.append(f"{ident}: no section {s}")
                elif s:
                    cited.setdefault(s, collections.Counter())["doubtful"] += 1
            if labels["kind"] == "source" and re.sub(r"\s+", " ", texts["said"]) not in everything[re.split("[-:]", ident)[0]]:
                bad.append(f"{ident}: the edition does not print {texts['said']}")
        # What the edition cites in brackets in the text itself is on that section, as a link or as a doubtful one.
        for ident, text in printed.items():
            if re.search(r"\((?:Gen|Exod|Lev|Num|Deut)\. \d+,\s?\d+\)", text) and not cited.get(ident, {}).get("source") and not cited.get(ident, {}).get("doubtful"):
                bad.append(f"{ident}: a citation in the text is neither a link nor doubtful")
        return bad
    e.compute("citation", citation)
    e.compute("doubtful", doubtful, hides="philo-doubtful-citations")
    return {"philo": e, "philo-whole": rows(printed, everything), "philo-exchange": rows(printed, everything)}


def rows(printed, everything):
    """The importer's own two forms of Philo (docs/PHILO.md), in lines of JSON. They are held by the release that was approved, once
    every section of the edition is there in its own words, every note stands in its work, and every citation is on a section."""
    import json
    import re
    e = Expected()
    name = lambda urn: urn.replace("urn:cts:greekLit:tlg0018.", "").replace(".1st1K-grc1", "")
    row = lambda r: json.loads(r[4]["row"])

    def sections(found):
        have = {name(r[1]): words(row(r)["text"]) for r in found}
        return [f"{i}: missing, or not the edition's words" for i in sorted({*printed, *have})
                if have.get(i) is None or i not in printed or have[i] != words(printed[i])]

    def notes(found):
        texts = {w: words(t) for w, t in everything.items()}
        # One note may stand in another: then the outer one is compared line by line.
        outer = {row(r).get("parent") for r in found}
        pieces = lambda r: row(r)["text"].split("\n") if r[1] in outer else [row(r)["text"]]
        return [f"{r[1]}: not in the edition" for r in found if not all(words(x) in texts[row(r)["work"].split(".")[1]] for x in pieces(r))]
    known = lambda found: [f"{r[1]}: on no section" for r in found if row(r)["philo_id"] and name(row(r)["philo_id"]) not in printed]
    for stream, proof in (("works", lambda found: [] if {r[1].split(".")[1] for r in found} == set(everything) else ["not the edition's works"]),
                          ("sections", sections), ("philo", sections), ("notes", notes), ("citations-source", known), ("citations-inferred", known)):
        e.compute(stream, lambda found, proof=proof: proof(found) if found else [])
    return e


# The names Field prints, as they stand on nearly every reading.
SIGLA = {"Ἀ.": "aquila", "Σ.": "symmachus", "Θ.": "theodotion", "Ο΄.": "septuagint", "Ε΄.": "quinta", "Ϛ΄.": "sexta", "S΄.": "sexta", "Ζ΄.": "septima",
         "Οἱ Γ΄.": "the-three", "Οἱ λοιποί.": "the-rest", "Λ.": "lucian", "Πάντες.": "all", "Ὁ Σύρος.": "syrian", "Ὁ Ἑβραῖος.": "hebrew", "Τὸ Σαμαρειτικόν.": "samaritan"}


@derives("hexapla")
def hexapla(where, root):
    import collections
    import re
    e = Expected()
    volume_2 = set("JOB PSA PRO ECC SNG ISA JER LAM EZK DAN HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL".split())
    names = dict(zip(TANAKH, ("Genesis Exodus Leviticus Numbers Deuteronomy Joshua Judges I_Samuel II_Samuel I_Kings II_Kings Isaiah Jeremiah Ezekiel Hosea Joel "
                              "Amos Obadiah Jonah Micah Nahum Habakkuk Zephaniah Haggai Zechariah Malachi Psalms Proverbs Job Song_of_Songs Ruth Lamentations "
                              "Ecclesiastes Esther Daniel Ezra Nehemiah I_Chronicles II_Chronicles").split()))
    signs = str.maketrans({"∽": "÷", "⁓": "÷", "⌒": "÷"})
    heading = re.compile(r"\s*(?:CAP\.|CAPUT\b|PSALM\.|PSALMUS\b|\[CAP\.|PROV|ADDENDA|SUSANNA)")

    def footnotes(path):
        """[(section, number, text)]; a new chapter on the page begins a new section."""
        out, section = [], 0
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        for line in (text.split("--- Fußnoten", 1)[-1] if "--- Fußnoten" in text or path.parts[-3] == "footnotes-en" else "").split("\n"):
            m = re.match(r"\[(\d+)\]\s*(.*)$", line)
            if heading.match(line):
                section += 1
            elif m:
                out.append([section, int(m[1]), m[2]])
            elif out and line.strip() and not line.startswith(("[Bogen", "---", "TOM.")):
                out[-1][2] += " " + line.strip()
        return out

    units, lines, bodies = {}, {}, {}
    for code, name in names.items():
        volume = 2 if code in volume_2 else 1
        notes, last = {}, None
        for path in sorted((where / "transcription" / name.lower().replace("_", "-")).glob("[0-9]*.txt")):
            english = {(s, n): t for s, n, t in footnotes(where / "footnotes-en" / path.parent.name / path.name)}
            for s, n, latin in footnotes(path):
                if latin.startswith("(Forts.)") and last:
                    notes[last][0] += " " + latin[8:].strip()
                    more = english.get((s, n), "")
                    if more.startswith("(Forts.)") and notes[last][1]:
                        notes[last][1] += " " + more[8:].strip()
                else:
                    last = f"{volume}.{path.stem}.{s}.{n}"
                    notes[last] = [latin, english.get((s, n), "")]
            text = path.read_text(encoding="utf-8")
            body = text.split("--- Text", 1)[1].split("--- Fußnoten", 1)[0] if "--- Text" in text else ""
            lines[code, path.stem] = [x.strip().translate(signs) for x in body.split("\n") if re.search("[α-ωa-z]", x) and not heading.match(x) and not x.startswith("@")]
            bodies[code, path.stem] = body.translate(signs)
        for ident, (latin, english) in notes.items():
            e.add("note", ident, {}, True, {"latin": exact(latin.strip()), "english": exact(english.strip())})
        units[code] = [u for us in gate.read(where / f"data/{name}.json")["verses"].values() for u in us]
    notes_known = {r[1] for r in e.records}
    corrections = gate.read(root / "tools/hexapla/corrections.json")
    slips = [((key[:3], c["leaf"]), words(c["from"]), words(c["to"])) for key, cs in corrections.items() for c in cs]

    def put_right(said, place):
        """The four slips of the transcription that a scan settles (tools/hexapla/corrections.json)."""
        for where_, wrong, right in slips:
            said = said.replace(wrong, right) if where_ == place else said
        return said
    leaf_of, printed_of, readings_of = {}, {}, {}

    def page(found):
        for _, ident, _, _, t in found:
            leaf_of.setdefault(ident.rpartition("/")[0], []).append((ident.split(".")[0], t["leaf"]))
        return sorted({f"no leaf {p}" for ps in leaf_of.values() for p in ps if p not in lines})

    def entry(found):
        """Every line the pages print is in an entry of that page, every unit of the source's data in one of its leaf, and the
        entries hold nothing that their pages do not print."""
        there, bad = {}, []
        for _, ident, _, _, t in found:
            printed_of[ident] = t["printed"]
            for place in leaf_of.get(ident, [None]):
                there.setdefault(place, []).append(t)
        for place, printed in lines.items():
            hebrew = "\0".join(words(t["hebrew"]) for t in there.get(place, []))
            latin = "\0".join(t["latin"] for t in there.get(place, []))
            greek = "\0".join(t["printed"] for t in there.get(place, []))
            for line in printed:
                said = words(re.sub(r"^[HL]: ", "", line))
                side = hebrew if line.startswith("H: ") else latin + greek if line.startswith("L: ") else greek + latin
                # A chapter's list of signs is an entry for each verse: "2. ... 3, 4. ..."
                pieces = [said] if said in side else [words(x) for x in re.split(r"(?:^|\s)\d+(?:,\s*\d+)*(?: \(bis\))?\.\s", re.sub(r"^\s*Cap\.\s*[IVXL]+\.", "", line))]
                if not all(x in side or put_right(x, place) in side for x in pieces):
                    bad.append(f"{place}: no entry has the line {line[:120]}")
        for code, found_ in units.items():
            for u in found_:
                said = words(u["t"].translate(signs))
                if not any((said in t["printed"] or put_right(said, (code, u["leaf"])) in t["printed"]) and (u.get("cont") or words(u["h"]) == words(t["hebrew"])) for t in there.get((code, u["leaf"]), [])):
                    bad.append(f"{code} {u['leaf']}: no entry has {u['h']} {u['t'][:100]}")
        for ident, printed in printed_of.items():
            whole = words(" ".join(bodies.get(place, "") for place in leaf_of.get(ident, [])))
            whole += "".join(put_right(whole, place) for place in leaf_of.get(ident, []) if put_right(whole, place) != whole)
            if collections.Counter(printed) - collections.Counter(whole):
                bad.append(f"{ident}: words that its pages do not print")
        return bad

    def reading(found):
        """A reading stands in its entry's printed text, under the name printed there."""
        bad = []
        for _, ident, labels, _, t in found:
            entry_ = ident.rpartition(".")[0]
            readings_of.setdefault(entry_, []).append(ident)
            if collections.Counter(words(t["text"])) - collections.Counter(printed_of.get(entry_, "")) or \
                    collections.Counter(words(labels["label"])) - collections.Counter(printed_of.get(entry_, "")):
                bad.append(f"{ident}: not in its entry as printed")
            sign = SIGLA.get(labels["label"])
            if sign and sign != (labels["named"] if labels["translator"] == "uncertain" else labels["translator"]):
                bad.append(f"{ident}: printed {labels['label']}, given to {labels['translator']}")
        return bad

    e.compute("page", page)
    e.compute("entry", entry)
    e.compute("reading", reading)
    e.compute("reading-note", lambda found: sorted({t["note"] for *_, t in found} - notes_known))
    e.compute("loose-note", lambda found: sorted({r[1] for r in found} - notes_known))
    e.compute("translator", lambda found: sorted(set(SIGLA.values()) - {r[1] for r in found}))
    return {"hexapla": e}


# -- Writing the expectations ----------------------------------------------------------------------------------

def compare(expected, found, show=5):
    """Record by record, what the pack has otherwise than the sources say."""
    import collections
    want, have = expected.built(), collections.Counter(map(plain, found))
    out = []
    for name, d in (("only in the sources", want - have), ("only in the pack", have - want)):
        out += [f"{sum(d.values())} records {name}"] * bool(d) + [f"  {name}: {str(r)[:300]}" for r in sorted(d)[:show]]
    return out


def written(pack, channel, expected, pins):
    streams = lambda records: gate.finished(gate.summary(records))
    rules = sorted({*expected.removed, *expected.added})
    allowed = {rule: {"removed": streams(expected.removed.get(rule, [])), "added": streams(expected.added.get(rule, []))} for rule in rules}
    for sides in allowed.values():
        for side in sides.values():
            for s in side.values():
                s.pop("groups", None)
    return {"pack": pack, "channel": channel, "sources": pins, "computed": sorted(expected.computed),
            "streams": streams(expected.records), "allowed": allowed}


def main():
    import argparse
    import datetime
    import check
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("channels", nargs="+", metavar="CHANNEL", help="'all', or of: " + ", ".join(DERIVED))
    args.add_argument("--sources", type=Path, required=True)
    args.add_argument("--packs", type=Path, required=True, help="the approved release: NAME.sqlite or NAME.sqlite.xz")
    args.add_argument("--write", metavar="REASON", help="write the expectations, for this reason, which expectations.tsv keeps")
    a = args.parse_args()
    if a.write is not None and (not gate.said_plainly(a.write) or gate.VIEWPOINT.search(a.write)):
        raise SystemExit("--write needs a plain reason, and never one of viewpoint")
    where, g = gate.read(a.sources), check.Gate()
    registered, files, wrong = g.packs(), check.pack_files(a.packs), 0
    for channel in DERIVED if a.channels == ["all"] else a.channels:
        at_ = where[channel]
        for pack, expected in DERIVED[channel](Path(at_) if isinstance(at_, str) else {k: Path(v) for k, v in at_.items()}, g.root).items():
            p = registered[pack]
            path = g.root / p["file"] if "file" in p else files.get(pack) or next((x for x in [a.packs / pack] if x.is_dir()), None)
            if path is None:
                raise SystemExit(f"{pack}: not in {a.packs}")
            with check.unpacked(path) as opened:
                found = list(readers.records(p["reader"], opened))
                digest = check.digest_of(opened)
            problems = expected.take(found) + compare(expected, found)
            print(f"{pack}: {len(found)} records, {len(problems) or 'no'} problems", *problems[:30], sep="\n  ", flush=True)
            wrong += bool(problems)
            if a.write is None:
                continue
            if problems:
                print(f"  {pack}: not written")
                continue
            pins = {name: gate.sha256((g.root / name).read_bytes()) for name in p["sources"]}
            text = gate.write(g.here / "expected" / f"{pack}.json", written(pack, channel, expected, pins))
            gate.write(g.here / "built" / f"{pack}.json", {"pack": pack, "sha256": digest, "streams": gate.finished(gate.summary(found))})
            lock(g.here / "expectations.tsv", pack, text, datetime.date.today().isoformat(), a.write)
    raise SystemExit(f"{wrong} packs are not what their sources say" if wrong else 0)


def lock(path, pack, digest, date, reason):
    """expectations.tsv: PACK, the hash of its expectations, when they were written and why."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else ["# pack\tsha256 of expected/PACK.json\tdate\treason"]
    rows = {line.split("\t")[0]: line for line in lines[1:]}
    if pack not in rows or rows[pack].split("\t")[1] != digest:
        rows[pack] = "\t".join((pack, digest, date, reason))
    path.write_text("\n".join([lines[0], *(rows[k] for k in sorted(rows))]) + "\n", encoding="utf-8")


english.register_derivers(sys.modules[__name__])
hebrew_dictionary.register_derivers(sys.modules[__name__])
gazetteer.register_derivers(sys.modules[__name__])
peshitta.register_derivers(sys.modules[__name__])

if __name__ == "__main__":
    main()
