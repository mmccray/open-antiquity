import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

from support import HERE, ROOT

import import_philo as philo
import oalib as oa
import scripture_refs as refs

FIXTURE = HERE / "fixtures/philo"
URN = "urn:cts:greekLit:tlg0018.tlg901.1st1K-grc1"


def fixture():
    """The made-up source as {path: bytes}, with its lock."""
    source, files = {}, []
    for path in sorted(FIXTURE.rglob("*.xml")):
        data = path.read_bytes()
        if path.name == "septuagint.xml":
            name, role = "data/tlg0527/tlg001/x.xml", "septuagint GEN"
        else:
            name = "data/tlg0018/%s/%s" % (path.parent.name, path.name)
            role = "titles" if path.name == "__cts__.xml" else "text"
        source[name] = data
        files.append({"path": name, "role": role, "size": len(data), "sha256": oa.sha256_bytes(data)})
    return source, {"repository": "o/r", "commit": "c" * 40, "folders": ["data/tlg0018", "data/tlg0527"], "files": files}


class Import(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source, cls.lock = fixture()
        cls.built, cls.report = philo.packs(cls.source, cls.lock)
        native, exchange = cls.built[philo.NATIVE], cls.built[philo.EXCHANGE]
        cls.rows = {n: philo.rows_of(d) for n, d in native.items() if n.endswith(".jsonl")}
        cls.exchange = {n: philo.rows_of(d) for n, d in exchange.items() if n.endswith(".jsonl")}
        cls.sections = {s["id"][len(URN) + 1:]: s for s in cls.rows["sections.jsonl"]}

    def test_only_cc_by_sa_works_are_taken(self):
        self.assertEqual([w["id"] for w in self.rows["works.jsonl"]], ["tlg0018.tlg901"])
        reasons = {e["path"].split("/")[2]: e["reason"] for e in self.report["excluded"]}
        self.assertIn("NonCommercial", reasons["tlg902"])
        self.assertEqual(reasons["tlg903"], "no license")

    def test_identifiers_and_divisions(self):
        self.assertEqual([(s["id"], s["book"], s["section"]) for s in self.rows["sections.jsonl"]],
                         [(URN + ":1.1", "1", "1"), (URN + ":1.2", "1", "2"), (URN + ":2.1", "2", "1")])
        work = self.rows["works.jsonl"][0]
        self.assertEqual([(h["in"], h["text"]) for h in work["heads"]], [(URN, "ΦΙΛΩΝΟΣ"), (URN + ":1", "ΛΟΓΟΣ ΠΡΩΤΟΣ")])
        self.assertEqual([t["title"] for t in work["titles"]], ["Opus Fictum", "A Made-up Work"])

    def test_line_ends_hyphens_and_editorial_marks(self):
        s = self.sections["1.1"]
        self.assertEqual(s["text"], "πρῶτον μὲν οὖν λόγος καὶ νόμος καλὸς καὶ [κακὸς] ἔργον * * * τέλος.")
        self.assertEqual([(e["type"], s["text"][e["start"]:e["end"]]) for e in s["editorial"]],
                         [("add", "καλὸς"), ("bracketed", "[κακὸς]"), ("gap", "* * *")])
        marks = [(m["type"], m.get("n"), s["text"][:m["at"]][-3:]) for m in s["marks"]]
        self.assertEqual(marks, [("pb", "v.1.p.1", ""), ("milestone", "1", ""), ("hyphen", "-", " λό"), ("lb", "2", " νό")])

    def test_verse_lines_replaced_readings_and_a_page_break(self):
        s = self.sections["1.2"]
        self.assertIn("(ibid. 3), ὁ δὲ ποιητής·\nπρῶτος στίχος,\nδεύτερος στίχος.\nοὕτως", s["text"])
        self.assertIn("τέλος τοῦ ὀρθοῦ λόγου", s["text"])
        self.assertEqual([e["text"] for e in s["editorial"] if e["type"] == "sic"], ["ὁ", "ὀρθου"])
        page = next(m for m in s["marks"] if m["type"] == "pb")
        self.assertTrue(s["text"][page["at"]:].startswith("ποιητής"))

    def test_gaps_are_marked_and_unicode_is_normalised(self):
        s = self.sections["2.1"]
        self.assertEqual(s["text"], "τὸ ε\u03ac\u03bd (Gen. 21,ὁ) <οὐ>.")
        self.assertEqual(s["editorial"][0], {"type": "gap", "start": 3, "end": 3, "text": "", "extent": "2 lines"})

    def test_notes_stay_out_of_the_text(self):
        notes = self.rows["notes.jsonl"]
        self.assertEqual([(n["type"], n["at"]) for n in notes], [("marginal", 0), ("footnote", 67), ("footnote", 70)])
        self.assertEqual(notes[2]["parent"], notes[1]["id"])
        self.assertEqual(notes[1]["text"].split("\n")[1], "2 Gen. 1,1. Exod. 22,2 sqq.")
        self.assertEqual(self.sections["1.1"]["notes"], [notes[0]["id"], notes[1]["id"]])

    def test_source_citations(self):
        rows = [(c["where"], c["raw"], c["book"], [tuple(v.values()) for v in c["verses"]], c.get("ibid", False))
                for c in self.rows["citations-source.jsonl"]]
        self.assertEqual(rows, [
            ("text", "Gen. 1, 1", "GEN", [(1, 1, 1)], False),
            ("text", "ibid. 3", "GEN", [(1, 3, 3)], True),
            ("text", "Psalm. 22, 1", "PSA", [(22, 1, 1)], False),
            ("text", "Exod. 22, 1. 2", "EXO", [(22, 1, 1), (22, 2, 2)], False),
            ("text", "Exod. 38, 15", "EXO", [(38, 15, 15)], False),
            ("apparatus", "Gen. 1,1", "GEN", [(1, 1, 1)], False),
            ("apparatus", "Exod. 22,2 sqq.", "EXO", [(22, 2, 2, "sqq")], False),
            ("apparatus", "Lev. 19,28", "LEV", [(19, 28, 28)], False),
            ("apparatus", "Num. 13,17", "NUM", [(13, 17, 17)], False)])
        self.assertEqual(self.report["unread_citations"], [{"in": URN + ":2.1", "raw": "(Gen. 21,ὁ)"}])

    def test_inferred_matches_are_separate_and_never_certain(self):
        row, = self.rows["citations-inferred.jsonl"]
        self.assertEqual((row["book"], row["verses"], row["words"]), ("GEN", [{"chapter": 1, "first": 1, "last": 1}], 11))
        self.assertEqual((row["confidence"], row["agrees_with_source"], row["certain"]), ("high", True, False))
        self.assertTrue(all(r["kind"] == "source" for r in self.exchange["citations-source.jsonl"]))
        self.assertEqual(self.exchange["citations-inferred.jsonl"], [])  # the source names the same verse

    def test_exchange_pack(self):
        rows = self.exchange["philo.jsonl"]
        self.assertEqual(list(rows[0]), ["id", "work", "title", "book", "section", "text"])
        self.assertIn("νόμος ⟨καλὸς⟩ καὶ [κακὸς]", rows[0]["text"])
        manifest = json.loads(self.built[philo.EXCHANGE]["manifest.json"].decode("utf-8"))
        self.assertEqual((manifest["schema_version"], manifest["license"]), (1, "CC BY-SA 4.0"))
        self.assertEqual(manifest["verse_numbers_version"], 2)  # tells a reader that no chapter is left in Swete's numbers
        self.assertEqual({f["name"] for f in manifest["files"]}, set(self.built[philo.EXCHANGE]) - {"manifest.json"})

    def test_same_input_gives_the_same_bytes(self):
        self.assertEqual(philo.packs(self.source, self.lock)[0], self.built)

    def test_verify_accepts_the_pack_and_sees_a_lost_word(self):
        problems, counts = philo.verify(self.source, self.built)
        self.assertEqual((problems, len(counts)), ([], 1))
        for old, new in (("τέλος", "τέλο"), ("sic in codd.", "")):
            broken = copy.deepcopy(self.built)
            files = broken[philo.NATIVE]
            for name in ("sections.jsonl", "notes.jsonl"):
                files[name] = files[name].replace(old.encode("utf-8"), new.encode("utf-8"))
            self.assertTrue(philo.verify(self.source, broken)[0])

    def test_corrections_are_credited(self):
        credit = self.built[philo.NATIVE]["ATTRIBUTION.md"].decode("utf-8")
        for words in ("Test Person: Corrected and encoded the text", "Made more than 3 corrections.", "Test Fund: funder"):
            self.assertIn(words, credit)

    def test_text_outside_a_section_is_an_error(self):
        path = "data/tlg0018/tlg901/tlg0018.tlg901.1st1K-grc1.xml"
        data = self.source[path].replace("<head>ΛΟΓΟΣ ΠΡΩΤΟΣ</head>".encode(), "λόγος".encode())
        with self.assertRaises(philo.PhiloError):
            philo.Work(data, path)


class References(unittest.TestCase):
    def places(self, text, previous=None):
        return [(c["book"], *p) for c in refs.parse(text, previous)[0] for p in c["places"]]

    def test_forms(self):
        self.assertEqual(self.places("Gen. 2,10 —14"), [("GEN", 2, 10, 14, None)])
        self.assertEqual(self.places("Gen. 2, 25. 3,1"), [("GEN", 2, 25, 25, None), ("GEN", 3, 1, 1, None)])
        self.assertEqual(self.places("III Reg. 15,11 IV Reg. 18, 3 al."), [("1KI", 15, 11, 11, None), ("2KI", 18, 3, 3, None)])
        self.assertEqual(self.places("Gen. 16, 6—12, om. 10"), [("GEN", 16, 6, 9, None), ("GEN", 16, 11, 12, None)])
        self.assertEqual(self.places("Gen. 34"), [("GEN", 34, None, None, None)])
        self.assertEqual(self.places("Lev. 26, 19. δευτ. 28,23"), [("LEV", 26, 19, 19, None), ("DEU", 28, 23, 23, None)])
        self.assertEqual(self.places("ibid. 5,7", ("LEV", 4, 1, 1)), [("LEV", 5, 7, 7, None)])
        self.assertEqual(self.places("ibid."), [])

    def test_a_line_number_is_not_a_verse(self):
        self.assertEqual(self.places("Deut. 13,12. 18 Lev. 19,28"), [("DEU", 13, 12, 12, None), ("LEV", 19, 28, 28, None)])
        self.assertEqual(self.places("Gen. 6,13 — 819"), [("GEN", 6, 13, 13, None)])

    def test_hebrew_numbers(self):
        for place, hebrew in {
                ("GEN", 31, 55): (32, 1), ("GEN", 32, 28): (32, 29), ("EXO", 22, 1): (21, 37), ("LEV", 6, 20): (6, 13),
                ("LEV", 7, 24): (7, 34), ("NUM", 13, 17): (13, 16), ("NUM", 16, 47): (17, 12), ("NUM", 30, 10): (30, 10),
                ("DEU", 23, 1): (23, 2), ("DEU", 5, 16): (5, 16), ("DEU", 5, 31): (5, 28), ("EXO", 20, 15): (20, 13),
                ("PSA", 22, 1): (23, 1), ("PSA", 113, 25): (115, 17), ("PSA", 9, 22): (10, 1), ("1SA", 1, 28): (1, 28)}.items():
            self.assertEqual(refs.hebrew_verse(*place), (hebrew, None), place)
        self.assertIsNone(refs.hebrew_verse("EXO", 38, 15)[0])

    def test_hebrew_numbers_where_swete_lacks_a_number_or_turns_two_verses_round(self):
        for place, hebrew in {
                ("EXO", 21, 15): (21, 15), ("EXO", 21, 16): (21, 17), ("EXO", 21, 17): (21, 16), ("EXO", 21, 18): (21, 18),
                ("EXO", 25, 5): (25, 5), ("EXO", 25, 6): (25, 7), ("EXO", 25, 34): (25, 35), ("EXO", 25, 40): (25, 40),
                ("DEU", 14, 13): (14, 13), ("DEU", 14, 14): (14, 15), ("DEU", 14, 28): (14, 29)}.items():
            self.assertEqual(refs.hebrew_verse(*place), (hebrew, None), place)


class PrintedLines(unittest.TestCase):
    def test_section_of_a_line(self):
        rows = [(1, 0), (None, 0), ("section", 1), (None, 1), (None, 1), (5, 1), (None, 2)]
        self.assertEqual([philo.sections_of_line(rows, n) for n in (1, 2, 3, 4, 5)], [[0], [0, 1], [1], [1], [1, 2]])
        self.assertEqual(philo.sections_of_line([(1, 0), (15, 0), (10, 1)], 3), [])


class Source(unittest.TestCase):
    def test_lock(self):
        lock = oa.read_json(philo.LOCK)
        self.assertRegex(lock["commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(sum(f["role"] == "text" for f in lock["files"]), 31)

    def test_fetch_checks_what_it_downloads(self):
        data = b"x"
        lock = {"repository": "o/r", "commit": "c", "files": [{"path": "a/b.xml", "size": 1, "sha256": oa.sha256_bytes(data)}]}
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(philo.PhiloError):
                philo.fetch(folder, lock, lambda url: io.BytesIO(b"y"))
            philo.fetch(folder, lock, lambda url: io.BytesIO(data))
            self.assertEqual(philo.load_source(folder, lock), {"a/b.xml": data})
            Path(folder, "a/b.xml").write_bytes(b"y")
            with self.assertRaises(philo.PhiloError):
                philo.load_source(folder, lock)


if __name__ == "__main__":
    unittest.main()
