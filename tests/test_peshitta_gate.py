"""Tests for the Peshitta integrity gate reader, acceptance of valid packs, and rejection of corrupted/altered packs."""
import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integrity"))
import check  # noqa: E402
import derive  # noqa: E402
import gate  # noqa: E402
import peshitta  # noqa: E402
import readers  # noqa: E402

SAMPLE_LINES = [
    {
        "kind": "about",
        "text": "peshitta-nt",
        "title": "Syriac New Testament (Peshitta)",
        "release": "peshitta-v1",
        "language": "syc",
        "direction": "rtl",
        "books": ["MAT"],
        "verses": 1,
        "words": 1,
        "glosses": 1,
        "text_license": "Public Domain",
        "license": "CC BY 4.0",
        "gloss_label": "automatic",
        "attribution": ["Text: BFBS 1920", "Digital: CrossWire"],
        "not_in_this_edition": ["2PE"],
    },
    {
        "kind": "gloss",
        "n": 1,
        "id": "syr-lemma:ܟܬܒܐ",
        "lemma": "ܟܬܒܐ",
        "hebrew": "כתבא",
        "gloss": "book",
        "label": "automatic",
        "by": "list",
        "entry": "syr:jennings:01123",
        "sure": "entry",
        "part": "noun",
    },
    {
        "kind": "verse",
        "id": "syr:MAT.1.1",
        "ref": "MAT.1.1",
        "miqra": "MAT.1.1",
        "number": 100001001,
        "greek": ["MAT.1.1"],
        "words": [["ܟܬܒܐ", "כתבא", 1, {"vowels": ["ܟܬ݂ܵܒ݂ܵܐ", "כתָֿבָֿא"]}]],
    },
]


class PeshittaGateTests(unittest.TestCase):
    """Verify the integrity gate accepts valid Peshitta .jsonl.gz packs and rejects corrupted or altered ones."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for sub in ("integrity/expected", "integrity/built", "data/peshitta", "out"):
            (self.root / sub).mkdir(parents=True)
        (self.root / "pins.json").write_text("{}\n", encoding="utf-8")
        (self.root / "integrity/registry.json").write_text(
            json.dumps({
                "modules": ["peshitta"],
                "channels": {
                    "peshitta": {
                        "manifest": "data/peshitta/manifest.tsv",
                        "reader": "peshitta",
                        "folder": "data/peshitta",
                        "sources": ["pins.json"],
                    }
                },
                "files": {},
                "watched": ["data"],
                "not-packs": [],
            }),
            encoding="utf-8",
        )
        (self.root / "integrity/allowlist.json").write_text("[]", encoding="utf-8")
        self._write_pack(SAMPLE_LINES)
        plain = self.root / "out/peshitta-nt.jsonl"
        recs = list(readers.records("peshitta", plain))
        e = derive.Expected()
        for r in recs:
            e.add(*r)
        pins = {"pins.json": gate.sha256((self.root / "pins.json").read_bytes())}
        digest = gate.write(self.root / "integrity/expected/peshitta-nt.json", derive.written("peshitta-nt", "peshitta", e, pins))
        derive.lock(self.root / "integrity/expectations.tsv", "peshitta-nt", digest, "2027-01-01", "First expectations of the Peshitta toy")
        self._record_built()

    def _write_pack(self, lines):
        plain = self.root / "out/peshitta-nt.jsonl"
        text = "\n".join(json.dumps(x, ensure_ascii=False) for x in lines) + "\n"
        plain.write_text(text, encoding="utf-8")
        gz_path = self.root / "data/peshitta/peshitta-nt.jsonl.gz"
        gz_path.write_bytes(gzip.compress(plain.read_bytes()))
        (self.root / "data/peshitta/manifest.tsv").write_text(
            f"id\tfile\tunpacked_sha256\npeshitta-nt\tpeshitta-nt.jsonl.gz\t{gate.sha256(plain.read_bytes())}\n",
            encoding="utf-8",
        )

    def _record_built(self):
        plain = self.root / "out/peshitta-nt.jsonl"
        gate.write(
            self.root / "integrity/built/peshitta-nt.json",
            {
                "pack": "peshitta-nt",
                "sha256": gate.sha256(plain.read_bytes()),
                "streams": gate.finished(gate.summary(readers.records("peshitta", plain))),
            },
        )

    def _problems(self):
        g = check.Gate(self.root)
        out = g.unregistered() + g.locked() + g.allowed()
        for pack, p in g.packs().items():
            out += g.committed(pack, p)
            if where := g.artifact(pack, p):
                out += g.artifact_problems(pack, p, where)
        return out

    def test_accepts_valid_pack(self):
        self.assertEqual(self._problems(), [])

    def test_rejects_corrupted_gzip(self):
        (self.root / "data/peshitta/peshitta-nt.jsonl.gz").write_bytes(b"not-valid-gzip")
        with self.assertRaises(Exception):
            self._problems()

    def test_rejects_altered_pack_without_manifest_update(self):
        altered = [dict(SAMPLE_LINES[0]), dict(SAMPLE_LINES[1]), dict(SAMPLE_LINES[2], words=[["ܟܬܒܐ", "altered", 1]])]
        plain = self.root / "out/peshitta-nt.jsonl"
        plain.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in altered) + "\n", encoding="utf-8")
        (self.root / "data/peshitta/peshitta-nt.jsonl.gz").write_bytes(gzip.compress(plain.read_bytes()))
        problems = self._problems()
        self.assertTrue(any("is not" in p for p in problems), problems)

    def test_rejects_altered_gloss_label_even_if_built_updated(self):
        altered = [
            dict(SAMPLE_LINES[0]),
            dict(SAMPLE_LINES[1], label="human"),
            dict(SAMPLE_LINES[2]),
        ]
        self._write_pack(altered)
        self._record_built()
        problems = self._problems()
        self.assertTrue(any("label = 'automatic'" in p for p in problems), problems)

    def test_rejects_dropped_verse_even_if_built_updated(self):
        self._write_pack(SAMPLE_LINES[:2])
        self._record_built()
        problems = self._problems()
        self.assertTrue(any("dropped" in p for p in problems), problems)

    def test_real_repo_registers_peshitta_packs(self):
        g = check.Gate(ROOT)
        packs = g.packs()
        self.assertIn("peshitta-nt", packs)
        self.assertIn("peshitta-appendix", packs)
        self.assertEqual(g.committed("peshitta-nt", packs["peshitta-nt"]), [])
        self.assertEqual(g.committed("peshitta-appendix", packs["peshitta-appendix"]), [])
