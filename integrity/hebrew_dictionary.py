"""The data integrity reader and derivation of the Hebrew dictionary from Metzudat Zion (registry.json, "modules").

Every record is stated by the dataset's own lines, which derive.py reads here with code of its own: it does not call the compiler.
The label that says a simplified definition was written by AI is a label of each record, so it cannot be dropped or softened unseen."""
import json
from pathlib import Path

import readers
from gate import exact

LABEL = "Simplified definition written by AI from Metzudat Zion's explanation. These are not his words."
HIS = "sefaria-metzudat-zion"
TITLES = {"hebrew-dictionary": ("Hebrew dictionary from Metzudat Zion", "Public domain; CC BY 4.0"),
          "hebrew-dictionary-onkelos": ("Hebrew dictionary: renderings of Targum Onkelos", "CC BY-SA 4.0"),
          "hebrew-dictionary-septuagint": ("Hebrew dictionary: renderings of the Septuagint", "CC BY 4.0")}
MADE = ("method", "maker", "license")


@readers.reader("hebrew-dictionary")
def pack(t):
    for r in t("SELECT * FROM meta"):
        yield "meta", r["key"], {}, True, {"value": exact(r["value"])}
    for r in t("SELECT * FROM source"):
        yield "source", r["id"], {"license": r["license"]}, True, {k: exact(r[k]) for k in ("title", "author", "url", "version", "attribution", "changes")}
    for r in t("SELECT * FROM version"):
        yield "version", r["id"], {k: r[k] for k in ("language", "source", "license")}, True, {"title": exact(r["title"])}
    for r in t("SELECT * FROM entry"):
        yield "entry", r["id"], {k: r[k] for k in ("binyan", "pos", "language", "source")}, True, {"lemma": exact(r["lemma"]), "strong": r["strong"]}
    for r in t("SELECT * FROM sense"):
        yield "sense", r["id"], {k: r[k] for k in ("kind", "source", "license")}, True, {"entry": r["entry"], "n": str(r["n"]), "definition": exact(r["definition"]), "wordings": exact(r["wordings"])}
    for r in t("SELECT * FROM simplified"):
        yield "simplified", r["id"], {k: r[k] for k in ("label", *MADE)}, True, {"sense": r["sense"], "text": exact(r["text"])}
    for r in t("SELECT * FROM explains"):
        yield "explains", r["id"], {k: r[k] for k in ("confidence", *MADE)}, True, {"from": r["comment"], "to": r["sense"], "quote": exact(r["quote"]), "basis": exact(r["basis"])}
    for r in t("SELECT * FROM fits"):
        yield "fits", r["id"], {k: r[k] for k in MADE}, True, {"from": r["part"], "to": r["sense"], "basis": exact(r["basis"])}
    for r in t("SELECT * FROM rendering"):
        yield ("rendering", r["id"], {k: r[k] for k in ("version", "source", *MADE)}, True,
               {"entry": r["entry"], "form": exact(r["form"]), "forms": exact(r["forms"]), "counts": f"{r['n']} {r['count']} {r['counted']}", "places": r["places"]})


def _derive(dist, root, derive, packs):
    """The packs of one release, straight from the dataset's lines. The Septuagint's renderings have a release of their own."""
    lines = {"open": [], "sharealike": []}
    for path in sorted(Path(dist).glob("*/*.jsonl")):
        lines[path.stem] += map(json.loads, path.read_text(encoding="utf-8").splitlines())
    every = lines["open"] + lines["sharealike"]
    of = lambda table, rows=every: [r for r in rows if r["table"] == table]
    made = lambda r: {k: r[k] for k in MADE}
    out = {}
    for name, kind in packs:
        e = out[name] = derive.Expected()
        versions, sources, entries = set(), {"macula"}, set()
        for key, value in (("id", name), ("title", TITLES[name][0]), ("license", TITLES[name][1]), ("simplified_label", LABEL if name == "hebrew-dictionary" else ""),
                           ("dataset", json.loads((Path(root) / "tools/hebrew-dictionary/sources.json").read_text(encoding="utf-8"))["revision"])):
            e.add("meta", key, {}, True, {"value": exact(value)})
        for r in of("rendering", lines[kind]):
            if (r["text"] == "lxx") != (name == "hebrew-dictionary-septuagint"):
                continue
            versions.add(r["text"])
            sources.add(r["source"])
            entries.add(r["entry"])
            e.add("rendering", r["id"], {"version": r["text"], "source": r["source"], **made(r)}, True,
                  {"entry": r["entry"], "form": exact(r["form"]), "forms": exact(r.get("forms") or ""), "counts": f"{r['n']} {r['count']} {r['counted']}", "places": r["places"]})
        if name == "hebrew-dictionary":
            sources |= {HIS, "linked"}
            for r in of("sense"):
                if r["id"].startswith("mz:"):
                    entries.add(r["entry"])
                    e.add("sense", r["id"], {"kind": r["kind"], "source": r["source"], "license": r["license"]}, True,
                          {"entry": r["entry"], "n": str(r["n"]), "definition": exact(r["definition"]), "wordings": exact(r["glosses"])})
            for r in of("adaptation"):
                e.add("simplified", r["id"], {"label": LABEL, **made(r)}, True, {"sense": r["of"], "text": exact(r["text"])})
            for r in of("link"):
                if r["to_id"].startswith("mz:") and r["type"] == "defines":
                    e.add("explains", r["id"], {"confidence": r["confidence"], **made(r)}, True, {"from": r["from_id"], "to": r["to_id"], "quote": exact(r["quote"]), "basis": exact(r["basis"])})
                elif r["to_id"].startswith("mz:") and r["type"] == "sense":
                    e.add("fits", r["id"], made(r), True, {"from": r["from_id"], "to": r["to_id"], "basis": exact(r["basis"])})
        for r in of("entry"):
            if r["id"] in entries:
                e.add("entry", r["id"], {"binyan": r.get("binyan") or "", "pos": r.get("pos") or "", "language": r["language"], "source": r["source"]}, True, {"lemma": exact(r["lemma"]), "strong": r["strong"]})
        seen = set()
        for r in of("text"):
            if r["id"] in versions - seen:
                seen.add(r["id"])
                e.add("version", r["id"], {k: r[k] for k in ("language", "source", "license")}, True, {"title": exact(r["title"])})
        for r in of("source"):
            if r["id"] in sources:
                sources.discard(r["id"])
                e.add("source", r["id"], {"license": r["license"]}, True, {k: exact(r.get(k) or "") for k in ("title", "author", "url", "version", "attribution", "changes")})
    return out


def register_derivers(derive):
    whole = (("hebrew-dictionary", "open"), ("hebrew-dictionary-onkelos", "sharealike"))
    greek = (("hebrew-dictionary-septuagint", "open"),)
    derive.derives("hebrew-dictionary")(lambda where, root: _derive(where, root, derive, whole))
    derive.derives("hebrew-dictionary-septuagint")(lambda where, root: _derive(where, root, derive, greek))
