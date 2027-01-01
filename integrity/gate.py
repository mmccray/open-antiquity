"""The data integrity gate: what a compiled pack must hold, by its sources, against what it does hold.

Python 3 standard library only; no network, no model, no vendor. The same file is in Miqra and in open-antiquity.

A record is (stream, id, labels, shown, texts): a kind of record, its own name, its labels (a speaker, an
edition, a licence, a confidence), whether the app may show it, and its words. `summary` turns records into counts and
sums. A sum adds up the SHA-256 of every record, so the order does not matter, sums can be added and taken away, and a
record that is dropped cannot be made good by another that is added. A sum over whole records also tells two records
that have changed places, which no count would.

    expected (from the sources, by derive.py)  -  removed  +  added (allowlist.json)  =  built (from the pack)

README.md in this folder explains the rest.
"""
import datetime
import hashlib
import html
import json
import re
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
MOD = 1 << 256
MANY = 80           # a label or a group with more values than this is only summed
SUMS = ("ids", "records", "texts")


class Broken(Exception):
    """The gate is shut. `problems` says why, a line each."""

    def __init__(self, problems):
        super().__init__("\n".join(problems))
        self.problems = problems


# -- Records and their sums ------------------------------------------------------------

def sha256(data):
    return hashlib.sha256(data).hexdigest()


def number(*parts):
    return int.from_bytes(hashlib.sha256("\x1f".join(parts).encode("utf-8", "surrogatepass")).digest(), "big")


def exact(text):
    """The text as it is, but for Unicode's own two ways to write one thing."""
    return unicodedata.normalize("NFC", text or "")


def words(text):
    """Letters, marks and digits alone, for a text whose markup, spaces or punctuation the compiler sets anew."""
    text = unicodedata.normalize("NFD", re.sub(r"</?[A-Za-z][^<>]*>", " ", html.unescape(text or "")))
    kept = [c for c in text if unicodedata.category(c)[0] in "LMN"]
    # A mark that is typed twice on one letter is one mark.
    return "".join(c for i, c in enumerate(kept) if not (i and c == kept[i - 1] and unicodedata.combining(c)))


def group(ident):
    """The book, work or section a record belongs to: only to say where something is wrong."""
    head = re.split(r"[.:#/ ]", ident, maxsplit=1)[0]
    return str(int(head) // 1_000_000) if head.isdigit() and len(head) > 3 else head


def summary(records):
    """{stream: {n, hidden, labels, groups, ids, records, texts}}"""
    out, sizes = {}, {}
    for stream, ident, labels, shown, texts in records:
        s = out.get(stream)
        if s is None:
            s = out[stream] = {"n": 0, "hidden": 0, "labels": {}, "groups": {}, "ids": 0, "records": 0, "texts": {}}
        ident = str(ident)
        labels = {k: str(v) for k, v in labels.items()}
        whole = [stream, ident, "shown" if shown else "hidden"]
        s["n"] += 1
        s["hidden"] += not shown
        s["ids"] = (s["ids"] + number(stream, ident)) % MOD
        for k in sorted(labels):
            whole += [k, labels[k]]
            counts = s["labels"].setdefault(k, {})
            counts[labels[k]] = counts.get(labels[k], 0) + 1
        for k in sorted(texts):
            whole += [k, texts[k]]
            s["texts"][k] = (s["texts"].get(k, 0) + number(ident, texts[k])) % MOD
        value = number(*whole)
        s["records"] = (s["records"] + value) % MOD
        g = s["groups"].setdefault(group(ident), [0, 0])
        g[0] += 1
        g[1] = (g[1] + value) % MOD
    return out


def finished(streams):
    """A summary as it is written: sums in hex, and long lists of labels or groups only counted and summed."""
    out = {}
    for name, s in sorted(streams.items()):
        labels = {}
        for k, counts in sorted(s["labels"].items()):
            if len(counts) > MANY:
                total = sum(number(v, str(n)) for v, n in counts.items()) % MOD
                labels[k] = {"*distinct": len(counts), "*sum": f"{total:064x}"}
            else:
                labels[k] = dict(sorted(counts.items()))
        out[name] = {"n": s["n"], "hidden": s["hidden"], "labels": labels, "ids": f"{s['ids']:064x}", "records": f"{s['records']:064x}",
                     "texts": {k: f"{v:064x}" for k, v in sorted(s["texts"].items())}}
        if 1 < len(s["groups"]) <= MANY:
            out[name]["groups"] = {g: [n, f"{v:064x}"[:16]] for g, (n, v) in sorted(s["groups"].items())}
    return out


def leaves(stream):
    """The parts of a written stream that can be added and taken away."""
    out = {("n",): stream["n"], ("hidden",): stream["hidden"], ("ids",): int(stream["ids"], 16), ("records",): int(stream["records"], 16)}
    for k, v in stream["texts"].items():
        out["texts", k] = int(v, 16)
    for k, counts in stream["labels"].items():
        if "*sum" not in counts:
            out.update({("labels", k, v): n for v, n in counts.items()})
    return out


def moved(streams, name, entries):
    """What the sources ask of a stream, once what the allowlist's entries allow is taken off or added."""
    total = leaves(streams[name]) if name in streams else {}
    for sign, side in ((-1, "removed"), (1, "added")):
        for e in entries:
            part = e.get(side, {}).get(name)
            for k, v in (leaves(part) if part else {}).items():
                total[k] = total.get(k, 0) + sign * v
    return {k: v % MOD if k[0] in SUMS else v for k, v in total.items() if (v % MOD if k[0] in SUMS else v)}


def differences(where, expected, built, entries=()):
    """What a pack has otherwise than its sources and the allowlist say; nothing, if all is well. `entries` are the
    {"removed": streams, "added": streams} that the expectations hold for each rule."""
    out = []
    for name in sorted({*expected, *built, *(s for e in entries for side in ("removed", "added") for s in e.get(side, {}))}):
        want = moved(expected, name, entries)
        have = {k: v for k, v in (leaves(built[name]) if name in built else {}).items() if v}
        # A label with very many values is held by the sum over whole records.
        skip = {k for s in (expected, built) if name in s for k, c in s[name]["labels"].items() if "*sum" in c}
        wrong = sorted(k for k in {*want, *have} if want.get(k, 0) != have.get(k, 0) and not (k[0] == "labels" and k[1] in skip))
        if not wrong:
            continue
        at = f"{where} {name}"
        n, m = want.get(("n",), 0), have.get(("n",), 0)
        if n != m:
            out.append(f"{at}: {m} records, and its sources give {n}: {'some were dropped' if m < n else 'some were added'}")
        elif ("ids",) in wrong:
            out.append(f"{at}: as many records as its sources give, but not the same ones")
        if ("hidden",) in wrong:
            out.append(f"{at}: {have.get(('hidden',), 0)} records are hidden, and its sources give {want.get(('hidden',), 0)}")
        for k in wrong:
            if k[0] == "labels":
                out.append(f"{at}: {k[1]} = {k[2]!r} on {have.get(k, 0)} records, and its sources give {want.get(k, 0)}")
            if k[0] == "texts":
                out.append(f"{at}: the words of its {k[1]} are not those of its sources")
        if wrong == [("records",)]:
            out.append(f"{at}: every count is right, but records have exchanged labels or words")
        if not entries and name in expected and name in built:
            a, b = expected[name].get("groups", {}), built[name].get("groups", {})
            places = [g for g in sorted({*a, *b}) if a.get(g) != b.get(g)]
            if places and len(places) < max(len(a), 2):
                out.append(f"{at}: look at {', '.join(places[:12])}")
    return out


# -- The allowlist ---------------------------------------------------------------------

EFFECTS = {"drop", "hide", "relabel", "text", "add"}
CATEGORIES = {
    "licence-hold": "the licence does not allow it there",
    "wrong-link": "wrong as a link, by a check that is recorded",
    "uncertain-link": "too uncertain as a link, by a stated measure",
    "not-carried": "the pack has no place for this kind of record, and never had",
    "numbering": "two numberings of the verses join or part it",
    "no-place": "its word or verse is not in the reader's text",
    "duplicate": "the source has the same record twice",
    "format": "only the writing of the record changes",
    "correction": "a slip in the source, put right from the source itself",
}
MAY_HIDE = {"licence-hold", "wrong-link", "uncertain-link", "duplicate"}
VIEWPOINT = re.compile(
    r"theolog|viewpoint|point of view|doctrin|dogma|relig|christian|christolog|messian|jewish|judais|rabbinic view|islam|muslim|cathol|protestant|"
    r"evangelic|orthodox|heret|heres|heterodox|supersession|trinit|interpretive|interpretative|interpretation|ideolog|\bbias|controvers|contentious|sensitiv|offen[sc]|"
    r"inappropriate|insensitive|one-sided|\bneutral|perspective|worldview|\bfaith|belief|believer|sectarian|politic|anachronis|disput|"
    r"disagree|unscholarly|not scholarly|objectionable|problematic|polemic|misleading to (?:readers|users)|soften|\btone\b", re.I)
FIELDS = {"id", "channel", "packs", "effect", "category", "where", "records", "fields", "reason", "date", "document"}


def a_date(text):
    try:
        return isinstance(text, str) and datetime.date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def said_plainly(text):
    return isinstance(text, str) and len(text.split()) >= 4


def entry_problems(e, root):
    """What is wrong with one entry of the allowlist."""
    name = f"allowlist {e.get('id') or '(no id)'}"
    out = [f"{name}: {k} is not a field" for k in sorted(set(e) - FIELDS)]
    for k in ("id", "channel", "where"):
        if not isinstance(e.get(k), str) or not e[k].strip():
            out.append(f"{name}: no {k}")
    if not e.get("packs") or not isinstance(e["packs"], list):
        out.append(f"{name}: it names no pack")
    if not (isinstance(e.get("records"), int) and e["records"] > 0):
        out.append(f"{name}: it does not say how many records it is for")
    if e.get("effect") in ("relabel", "text") and not e.get("fields"):
        out.append(f"{name}: it does not name the fields it changes")
    if not said_plainly(e.get("reason")):
        out.append(f"{name}: no reason, or none that says anything")
    if not a_date(e.get("date")):
        out.append(f"{name}: no date (YYYY-MM-DD)")
    if e.get("effect") not in EFFECTS:
        out.append(f"{name}: effect must be one of {', '.join(sorted(EFFECTS))}")
    if e.get("category") not in CATEGORIES:
        out.append(f"{name}: category must be one of {', '.join(sorted(CATEGORIES))}")
    said = " ".join(str(e.get(k, "")) for k in ("reason", "where", "category"))
    if VIEWPOINT.search(said):
        out.append(f"{name}: {VIEWPOINT.search(said)[0]!r}: data is never changed, hidden or dropped for its viewpoint, and the allowlist cannot allow it")
    if e.get("effect") == "hide" and e.get("category") not in MAY_HIDE:
        out.append(f"{name}: only {', '.join(sorted(MAY_HIDE))} may hide a record")
    if e.get("effect") in ("drop", "hide") and not (isinstance(e.get("document"), str) and (Path(root) / e["document"]).is_file()):
        out.append(f"{name}: no document of this repository that records the restriction")
    return out


def effect_problems(e, removed, added):
    """An entry does what it says it does, and nothing besides."""
    if e["effect"] == "drop":
        return ["it drops nothing"] * (not removed) + ["a drop adds records"] * bool(added)
    if e["effect"] == "add":
        return ["it adds nothing"] * (not added) + ["an addition drops records"] * bool(removed)
    out = []
    if set(removed) != set(added) or not removed:
        return ["it must have the same streams before and after"]
    for name in removed:
        a, b = removed[name], added[name]
        if (a["n"], a["ids"]) != (b["n"], b["ids"]):
            out.append(f"{name}: not the same records before and after")
        if e["effect"] != "hide" and a["hidden"] != b["hidden"]:
            out.append(f"{name}: it hides records and does not say so")
        if e["effect"] != "relabel" and a["labels"] != b["labels"]:
            out.append(f"{name}: it changes labels and does not say so")
        if e["effect"] != "text" and a["texts"] != b["texts"]:
            out.append(f"{name}: it changes words and does not say so")
    return out


# -- Files -----------------------------------------------------------------------------

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    """One stream to a line, so that a change can be read."""
    def lines(v, depth):
        if isinstance(v, dict) and depth and any(isinstance(x, (dict, list)) for x in v.values()):
            pad = " " * (4 - depth)
            return "{\n" + ",\n".join(f"{pad}{json.dumps(k, ensure_ascii=False)}: {lines(x, depth - 1)}" for k, x in v.items()) + "\n" + pad[1:] + "}"
        return json.dumps(v, ensure_ascii=False)
    text = lines(value, 3) + "\n"
    Path(path).write_text(text, encoding="utf-8")
    return sha256(text.encode())
