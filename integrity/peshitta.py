"""Data integrity reader and source derivation for the Syriac New Testament (Peshitta) packs."""
import collections
import json
import re
import struct
import zipfile
import zlib
from pathlib import Path

import readers
from gate import exact

APPENDIX = ("2PE", "2JN", "3JN", "JUD", "REV")
SEMKATH = str.maketrans({"\u0724": "\u0723", "V": "\u0721"})
PAUSE = "\u0700"
PEACE = "\u072b\u0720\u0721\u0710 \u0722\u0717\u0718\u0710 \u0725\u0721\u071f"

KJV_VERSES = {
    "MAT": "25 23 17 25 48 34 29 34 38 42 30 50 58 36 39 28 27 35 30 34 46 46 39 51 46 75 66 20",
    "MRK": "45 28 35 41 43 56 37 38 50 52 33 44 37 72 47 20",
    "LUK": "80 52 38 44 39 49 50 56 62 42 54 59 35 35 32 31 37 43 48 47 38 71 56 53",
    "JHN": "51 25 36 54 47 71 53 59 41 42 57 50 38 31 27 33 26 40 42 31 25",
    "ACT": "26 47 26 37 42 15 60 40 43 48 30 25 52 28 41 40 34 28 41 38 40 30 35 27 27 32 44 31",
    "ROM": "32 29 31 25 21 23 25 39 33 21 36 21 14 23 33 27",
    "1CO": "31 16 23 21 13 20 40 13 27 33 34 31 13 40 58 24",
    "2CO": "24 17 18 18 21 18 16 24 15 18 33 21 14",
    "GAL": "24 21 29 31 26 18",
    "EPH": "23 22 21 32 33 24",
    "PHP": "30 30 21 23",
    "COL": "29 23 25 18",
    "1TH": "10 20 13 18 28",
    "2TH": "12 17 18",
    "1TI": "20 15 16 16 25 21",
    "2TI": "18 26 17 22",
    "TIT": "16 15 15",
    "PHM": "25",
    "HEB": "14 18 19 16 14 20 28 13 28 39 40 29 25",
    "JAS": "27 26 18 17 20",
    "1PE": "25 25 22 19 14",
    "2PE": "21 22 18",
    "1JN": "10 29 24 21 21",
    "2JN": "13",
    "3JN": "14",
    "JUD": "25",
    "REV": "20 29 22 11 14 17 17 13 21 11 19 17 18 20 8 21 18 24 21 15 27 21",
}
KJV = {b: [int(n) for n in v.split()] for b, v in KJV_VERSES.items()}


@readers.reader("peshitta")
def pack(path):
    """Reads a compiled Peshitta JSONL pack into integrity records."""
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        kind = obj["kind"]
        if kind == "about":
            yield (
                "about",
                obj["text"],
                {
                    "release": obj["release"],
                    "language": obj["language"],
                    "text_license": obj["text_license"],
                    "license": obj["license"],
                    "gloss_label": obj["gloss_label"],
                },
                True,
                {
                    "title": exact(obj["title"]),
                    "books": exact(",".join(obj["books"])),
                    "verses": str(obj["verses"]),
                    "words": str(obj["words"]),
                    "glosses": str(obj["glosses"]),
                    "attribution": exact("\n".join(obj["attribution"])),
                    "notice": exact(obj.get("notice", "")),
                    "not_in_this_edition": exact(",".join(obj.get("not_in_this_edition", []))),
                },
            )
        elif kind == "gloss":
            yield (
                "gloss",
                f"{obj['id']}#{obj['n']}",
                {
                    "label": obj["label"],
                    "by": obj["by"],
                    "sure": obj["sure"],
                    "part": obj.get("part") or "",
                },
                True,
                {
                    "lemma": exact(obj["lemma"]),
                    "hebrew": exact(obj["hebrew"]),
                    "gloss": exact(obj["gloss"]),
                    "entry": exact(obj.get("entry") or ""),
                },
            )
        elif kind == "verse":
            yield (
                "verse",
                obj["ref"],
                {
                    "miqra": obj.get("miqra") or "",
                    "number": str(obj["number"]),
                    "mark": obj.get("mark") or "",
                    "after": obj.get("after") or "",
                },
                True,
                {
                    "syriac": exact(" ".join(w[0] for w in obj["words"])),
                    "hebrew": exact(" ".join(w[1] for w in obj["words"])),
                    "words": exact(json.dumps(obj["words"], ensure_ascii=False, separators=(",", ":"))),
                    "greek": exact(",".join(obj.get("greek") or [])),
                    "note": exact(obj.get("note") or ""),
                    "source": exact(obj.get("source") or ""),
                    "changes": exact("; ".join(obj.get("changes") or [])),
                    "mapping": exact(obj.get("mapping") or ""),
                },
            )
        else:
            raise ValueError(f"unknown Peshitta record kind: {kind!r}")


def _read_sword(zip_path):
    """Read raw CrossWire zText Peshitta module verses."""
    with zipfile.ZipFile(zip_path) as z:
        prefix = "modules/texts/ztext/peshitta/nt."
        bzs, bzv, bzz = (z.read(prefix + ext) for ext in ("bzs", "bzv", "bzz"))
    blocks = [zlib.decompress(bzz[o:o + n]) if n else b"" for o, n, _ in struct.iter_unpack("<III", bzs)]
    entries = [blocks[b][o:o + n] if n else b"" for b, o, n in struct.iter_unpack("<IIH", bzv)]
    out, i = {}, 2
    for book, chapters in KJV.items():
        i += 1
        for c, n in enumerate(chapters, 1):
            i += 1
            for v in range(1, n + 1):
                raw = entries[i].decode("utf-8")
                t = re.sub(r"<RF>.*?<Rf>|<note.*?</note>", " ", raw, flags=re.S)
                out[book, c, v] = " ".join(re.sub(r"<[^>]*>", " ", t).split())
                i += 1
    return out


def _source_verses(where):
    """Independently derive expected Syriac words per verse from CrossWire Peshitta.zip and text-fixes.tsv."""
    raw = _read_sword(where / "raw/crosswire/Peshitta.zip")
    moved = {}
    head, tail = raw["MRK", 3, 35].split(f" {PAUSE} ", 1)
    moved["MRK", 3, 35] = head + " " + PAUSE
    moved["MRK", 4, 1] = raw["MRK", 4, 1] + " " + tail
    moved["MRK", 9, 49], moved["MRK", 9, 50] = raw["MRK", 9, 49].split(" 50 ")
    a, b = raw["3JN", 1, 14].split(f" {PEACE} ")
    moved["3JN", 1, 14], moved["3JN", 1, 15] = a, f"{PEACE} {b}"

    fixes = collections.defaultdict(list)
    for line in (where / "hand/text-fixes.tsv").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            ref, was, now, nth, _why = line.split("\t")
            b, c, v = ref.split(".")
            fixes[b, int(c), int(v)].append((was, now, int(nth)))

    out = {"peshitta-nt": {}, "peshitta-appendix": {}}
    for book in KJV:
        pack_name = "peshitta-appendix" if book in APPENDIX else "peshitta-nt"
        for k in sorted(k for k in raw.keys() | moved.keys() if k[0] == book):
            text = moved[k] if k in moved else raw[k]
            words = [w.translate(SEMKATH) for w in text.split() if set(w) != {PAUSE}]
            for was, now, nth in fixes.pop(k, ()):
                at = [idx for idx, w in enumerate(words) if w == was]
                words[at[nth - 1]:at[nth - 1] + 1] = [now] if now else []
            out[pack_name][f"{k[0]}.{k[1]}.{k[2]}"] = " ".join(words)
    return out


def _derive(where, root, derive):
    """Derive expectations for peshitta-nt and peshitta-appendix from source files."""
    by_pack = _source_verses(where)
    out = {}
    for name, expected_verses in by_pack.items():
        e = out[name] = derive.Expected()
        expected_words = sum(len(v.split()) for v in expected_verses.values())

        def check_about(found, _name=name, _vc=len(expected_verses), _wc=expected_words):
            errs = []
            if len(found) != 1:
                return [f"expected 1 about record, found {len(found)}"]
            _, ident, labels, _, texts = found[0]
            if ident != _name:
                errs.append(f"about id {ident!r} != {_name!r}")
            if labels.get("text_license") != "Public Domain" or labels.get("license") != "CC BY 4.0":
                errs.append(f"unexpected licenses: {labels}")
            if labels.get("gloss_label") != "automatic":
                errs.append(f"gloss_label must be 'automatic', got {labels.get('gloss_label')!r}")
            if int(texts.get("verses", 0)) != _vc or int(texts.get("words", 0)) != _wc:
                errs.append(f"counts {texts.get('verses')}/{texts.get('words')} != {_vc}/{_wc}")
            return errs

        def check_gloss(found):
            errs = []
            seen_n = set()
            for _, ident, labels, _, texts in found:
                n = ident.rsplit("#", 1)[-1]
                if n in seen_n:
                    errs.append(f"duplicate gloss n {n}")
                seen_n.add(n)
                if labels.get("label") != "automatic":
                    errs.append(f"{ident}: label {labels.get('label')!r} != 'automatic'")
                if labels.get("by") not in ("list", "lexicon", "ai"):
                    errs.append(f"{ident}: invalid by {labels.get('by')!r}")
                if labels.get("sure") not in ("entry", "list", "no entry"):
                    errs.append(f"{ident}: invalid sure {labels.get('sure')!r}")
                if not texts.get("lemma") or not texts.get("hebrew") or not texts.get("gloss"):
                    errs.append(f"{ident}: missing lemma/hebrew/gloss")
            return errs

        def check_verse(found, _ev=expected_verses):
            errs = []
            seen = {}
            for _, ident, _, _, texts in found:
                seen[ident] = texts.get("syriac", "")
                if not texts.get("hebrew"):
                    errs.append(f"{ident}: empty hebrew transliteration")
            if set(seen) != set(_ev):
                missing = sorted(set(_ev) - set(seen))[:5]
                extra = sorted(set(seen) - set(_ev))[:5]
                errs.append(f"verse set mismatch: missing={missing}, extra={extra}")
            for ref, want in _ev.items():
                if ref in seen and seen[ref] != want:
                    errs.append(f"{ref}: syriac text differs from source")
            return errs

        e.compute("about", check_about)
        e.compute("gloss", check_gloss)
        e.compute("verse", check_verse)
    return out


def register_derivers(derive):
    derive.derives("peshitta")(lambda where, root: _derive(where, root, derive))
