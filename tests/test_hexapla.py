"""The Hexapla compiler: names, gaps, verses, licenses, scan checks. The fixture holds short real excerpts of the source.

Excerpts: Igor Mendel Itkin (ed.), Field's Hexapla 1.1.0, https://github.com/mitkin89/field-hexapla, CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/); shortened. No changes to the wording.
"""
import copy
import json
import re
import tempfile
import unittest
from pathlib import Path

from support import HERE, ROOT
import sys
sys.path.insert(0, str(ROOT / "tools/hexapla"))
import attribution  # noqa: E402
import compile_hexapla as hexapla  # noqa: E402
import field_source  # noqa: E402

FIXTURE = json.loads((HERE / "fixtures/hexapla/source.json").read_text(encoding="utf-8"))
BOOKS = {"GEN", "EXO", "JOS", "DAN", "2CH"}


def rows(text):
    return [("+".join(n["translator"] + "?" * n["doubt"] for n in r["names"]), r["kind"], r["text"])
            for r in attribution.split(text)]


class Attribution(unittest.TestCase):
    def test_one_text_for_each_name(self):
        self.assertEqual(rows("Ο΄. τὸ φῶς. Ἀ. σὺν τὸ φῶς. Σ. Θ. τὸ φέγγος."), [
            ("septuagint", "column", "τὸ φῶς."), ("aquila", "column", "σὺν τὸ φῶς."),
            ("symmachus+theodotion", "column", "τὸ φέγγος.")])

    def test_reading_in_brackets_is_taken_out(self):
        self.assertEqual(rows("Ο΄. καὶ διεχώρισεν (Σ. διέστειλεν) ὁ θεός."), [
            ("septuagint", "column", "καὶ διεχώρισεν ὁ θεός."), ("symmachus", "variant", "διέστειλεν")])

    def test_words_supplied_from_a_translator_stay_in_the_septuagint(self):
        self.assertEqual(rows("Ο΄. ※ Θ. ὄμβροι καὶ ↙ αἱ πηγαί."), [
            ("septuagint", "column", "※ ὄμβροι καὶ ↙ αἱ πηγαί."), ("theodotion", "supplied", "ὄμβροι καὶ")])

    def test_other_versions_are_not_forced_into_the_three(self):
        got = rows("Ε΄. α. Ϛ΄. β. S΄. γ. Ζ΄. δ. Οἱ Γ΄. ε. Οἱ λοιποί· ζ. Ἄλλος· η. Ὁ Σύρος· θ. Ὁ Ἑβραῖος· ι. Alia exempl. κ.")
        self.assertEqual([r[0] for r in got], ["quinta", "sexta", "sexta", "septima", "the-three", "the-rest",
                                               "anonymous", "syrian", "hebrew", "other-copies"])

    def test_doubted_names_are_uncertain(self):
        self.assertEqual([r[0] for r in rows("Ο΄. α. (Ἀ.) β. Σ. (fort. Ἀ.) γ.")],
                         ["septuagint", "aquila?", "symmachus?"])
        self.assertIn("fort. Ἀ.", attribution.split("Σ. (fort. Ἀ.) γ.")[0]["names"][0]["label"])

    def test_names_inside_a_text_do_not_split_it(self):
        self.assertEqual(rows("Ο΄. παρακλήτορες κακῶν πάντες. Σ. παρηγοροῦντες πάντες ἐπαχθεῖς ἐστε."), [
            ("septuagint", "column", "παρακλήτορες κακῶν πάντες."),
            ("symmachus", "column", "παρηγοροῦντες πάντες ἐπαχθεῖς ἐστε.")])

    def test_gaps_keep_their_dots(self):
        self.assertEqual(rows("Ἀ. . . διαφόρου . . Σ. .. υἱοὺς παίδων μου."), [
            ("aquila", "column", ". . διαφόρου . ."), ("symmachus", "column", ".. υἱοὺς παίδων μου.")])

    def test_vacat_is_kept(self):
        self.assertEqual(rows("Ο΄. Vacat. ※ καὶ ἀνέστη ↙.")[0][:2], ("septuagint", "column"))


class Import(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.tmp = Path(folder.name)
        cls.source = cls.tmp / "source"
        for name, value in FIXTURE.items():
            path = cls.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False), encoding="utf-8")
        cls.pin = dict(hexapla.read_json("sources.json"), files=hexapla.digests(cls.source))
        cls.work = cls.compile("first")
        cls.entries = {e["key"]: e for e in cls.work.entries}
        cls.out = cls.tmp / "first"

    @classmethod
    def compile(cls, name, corrections=None, checks=()):
        return hexapla.build(cls.source, cls.tmp / name, source=cls.pin, placements={}, corrections=corrections or {},
                             checks=list(checks), books=BOOKS)

    def readings(self, key, entries=None):
        return [(r["translator"], r["text"]) for r in (entries or self.entries)[key]["readings"]]

    def jsonl(self, name, out="first"):
        lines = (self.tmp / out / "field-hexapla" / name).read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    def test_text_after_a_page_break_goes_to_the_lemma_at_the_foot_of_the_page(self):
        units = FIXTURE["data/Genesis.json"]["verses"]["31:7"]
        self.assertEqual((units[1]["t"], units[2]["h"]), ("", units[0]["h"]))  # the source gives it to the lemma before
        self.assertEqual([t for t, _ in self.readings("GEN.31.7.1")], ["septuagint", "aquila", "symmachus"])
        self.assertEqual(self.readings("GEN.31.7.2")[1], ("aquila", "καὶ ἤλλαξε τὴν μίσθωσίν μου δέκα ἀριθμούς."))
        self.assertEqual([p[2] for p in self.entries["GEN.31.7.2"]["pages"]], ["0157", "0158"])

    def test_entry_missing_from_the_structured_data_is_restored(self):
        self.assertNotIn("Ἀδόμ", json.dumps(FIXTURE["data/Joshua.json"], ensure_ascii=False))
        self.assertTrue(self.entries["JOS.3.16.3"]["missing"])
        self.assertEqual(self.readings("JOS.3.16.3")[-1], ("symmachus", "ἀπὸ Ἀδόμ."))

    def test_verses_the_source_already_numbers_as_the_hebrew_are_not_moved_again(self):
        self.assertEqual({k: self.entries[k]["field_ref"] for k in ("EXO.20.14.1", "EXO.20.20.1", "EXO.8.22.1")},
                         {"EXO.20.14.1": "20:17", "EXO.20.20.1": "20:23", "EXO.8.22.1": "8:26 (22)"})

    def test_entries_without_a_lemma_move_with_their_neighbours(self):
        self.assertEqual(FIXTURE["data/Exodus.json"]["verses"]["20:20"][1]["h"], "")  # left at Field's number
        self.assertEqual(self.entries["EXO.20.17.2"]["how"], "shifted")
        self.assertEqual(self.entries["EXO.20.17.2"]["field_ref"], "20:20")

    def test_greek_additions_have_no_verse_and_are_reported(self):
        self.assertEqual([u["field_ref"] for u in self.work.report["unmapped"]], ["3:(77)", "3:(80)"])
        unmapped = self.jsonl("unmapped.jsonl")
        self.assertEqual(len(unmapped), 5)
        self.assertEqual({(r["book"], r["chapter"], r["verse"]) for r in unmapped}, {("DAN", None, None)})
        self.assertTrue(all(r["verse"] for r in self.jsonl("hexapla.jsonl")))

    def test_psalms(self):
        self.assertEqual([field_source.hebrew_psalm(*p) for p in ((8, 2), (9, 22), (68, 27), (113, 9), (115, 1), (147, 1), (148, 1))],
                         [(8, 2), (10, 1), (69, 27), (115, 1), (116, 10), (147, 12), (148, 1)])

    def test_notes_and_pages(self):
        row = next(r for r in self.jsonl("hexapla.jsonl") if r["id"] == "GEN.1.4.2.2")
        self.assertEqual((row["translator"], row["text"]), ("symmachus", "διέστειλεν"))
        self.assertIn("vol. I, p. 8 (scan origenhexapla01unknuoft, leaf 0120), at GEN 1:4", row["source_ref"])
        self.assertTrue(row["note"].startswith("[") and "[11] " in row["note"])

    def test_a_footnote_that_runs_over_the_page_keeps_its_end_in_both_languages(self):
        pages = [{"leaf": "0557", "notes": {(0, 35): "Cod. 58.", (0, 36): "Sic Comp., Arm. 1, Syro-"}},
                 {"leaf": "0558", "notes": {(0, 36): "(Forts.) hex., Vet. Lat.", (0, 1): "Cod. 108."}}]
        english = {"0557": {(0, 36): "So Comp., Arm. 1, Syro-"}, "0558": {(0, 36): "(Forts.) hex., Old Latin."}}
        self.assertEqual(field_source.continued(pages, english.get), {"0557.0.36": ("hex., Vet. Lat.", "hex., Old Latin.")})
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            unit = {"s": 0, "e": 0, "h": "דבר", "l": "", "t": "Ο΄. α.^1", "leaf": "1000", "pg": "9", "fn": ["1000.0.1"], "field": "1:1"}
            for name, text in {
                "data/Jonah.json": json.dumps({"verses": {"1:1": [unit]}, "notes": {"1000.0.1": {"la": "Sic Syro- hex.", "en": "So Syro-"}}}),
                "transcription/jonah/1000.txt": "S. 9\n--- Text\n@ 1:1\nH: דבר\nΟ΄. α.^1\n--- Fußnoten\n[1] Sic Syro-\n[2] Vide",
                "transcription/jonah/1001.txt": "S. 10\n--- Text\n--- Fußnoten\n[2] (Forts.) infra.",
                "footnotes-en/jonah/1000.txt": "--- Fußnoten\n[1] So Syro-\n[2] See",
                "footnotes-en/jonah/1001.txt": "--- Fußnoten\n[2] (Forts.) below.",
            }.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, encoding="utf-8")
            entries, loose, _ = field_source.read_book(root, "Jonah")
            self.assertEqual(entries[0]["parts"][0]["notes"], {1: ("1000.0.1", "Sic Syro- hex.", "So Syro-")})
            self.assertEqual(loose, [("1000.0.2", "Vide infra.", "See below.")])

    def test_a_list_of_signs_that_runs_over_the_page_keeps_the_words_after_the_break(self):
        """Numbers 25:4, "※ τῷ ↙ κυρίῳ": the sign is the last thing on its page."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            unit = lambda verse, text, leaf, notes: {"s": 0, "e": 0, "h": "", "l": "", "t": text, "leaf": leaf, "pg": "9", "fn": notes, "field": verse, "signs": True}
            for name, text in {
                "data/Numbers.json": json.dumps({"verses": {"25:4": [unit("25:4", "※", "0369", [])], "25:7": [unit("25:7", "χειρὶ ※ αὐτοῦ ↙.^15", "0370", ["0370.0.15"])]},
                                                 "notes": {"0370.0.14": {"la": "Sic.", "en": "So."}, "0370.0.15": {"la": "Idem.", "en": "The same."}}}),
                "transcription/numbers/0369.txt": "S. 257\n--- Text\n@ 25 (Zeichenliste)\nCap. XXV. 4. ※\n--- Fußnoten",
                "transcription/numbers/0370.txt": "S. 258\n--- Text\n@ 25 (Zeichenliste) (Forts.)\nτῷ ↙ κυρίῳ.^14 7. χειρὶ ※ αὐτοῦ ↙.^15\n--- Fußnoten\n[14] Sic.\n[15] Idem.",
                "footnotes-en/numbers/0370.txt": "--- Fußnoten\n[14] So.\n[15] The same.",
            }.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, encoding="utf-8")
            entries, loose, _ = field_source.read_book(root, "Numbers")
            self.assertEqual([[p["text"] for p in e["parts"]] for e in entries], [["※", "τῷ ↙ κυρίῳ.^14"], ["χειρὶ ※ αὐτοῦ ↙.^15"]])
            self.assertEqual((entries[0]["parts"][1]["notes"], loose), ({14: ("0370.0.14", "Sic.", "So.")}, []))

    def test_rows_have_exactly_the_agreed_fields(self):
        fields = ["id", "book", "chapter", "verse", "translator", "text", "note", "source_ref", "verified"]
        for name in ("hexapla.jsonl", "unmapped.jsonl"):
            self.assertTrue(all(list(r) == fields for r in self.jsonl(name)))
        ids = [r["id"] for n in ("hexapla.jsonl", "unmapped.jsonl") for r in self.jsonl(n)]
        self.assertEqual(len(ids), len(set(ids)))

    def test_schema_refuses_a_bad_row(self):
        schema, row = hexapla.read_json("schema.json"), self.jsonl("hexapla.jsonl")[0]
        self.assertTrue(hexapla.matches(row, schema["$defs"]["reading"], schema))
        for change in ({"translator": "Aquila"}, {"verse": None}, {"verified": "yes"}, {"extra": 1}):
            self.assertFalse(hexapla.matches({**row, **change}, schema["$defs"]["reading"], schema), change)

    def test_manifest_lists_every_file(self):
        folder = self.out / "field-hexapla"
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((manifest["schema_version"], manifest["license"], manifest["source_commit"]),
                         (1, "CC-BY-4.0", self.pin["commit"]))
        self.assertEqual({f["name"] for f in manifest["files"]} | {"manifest.json"}, {p.name for p in folder.iterdir()})
        for f in manifest["files"]:
            self.assertEqual(hexapla.sha256((folder / f["name"]).read_bytes()), f["sha256"])

    def test_two_runs_are_the_same_byte_for_byte(self):
        self.compile("second")
        first, second = ({p.relative_to(self.tmp / n).as_posix(): p.read_bytes()
                          for p in (self.tmp / n).rglob("*") if p.is_file()} for n in ("first", "second"))
        self.assertEqual(first, second)

    def test_morphology_is_never_read(self):
        for name in ("morphology/Genesis.json", "assessments/Genesis.json", "data/../morphology/Genesis.json"):
            with self.assertRaises(field_source.LicenseError):
                field_source.open_text(self.source, name)

    def test_changed_source_is_refused(self):
        pin = copy.deepcopy(self.pin)
        pin["files"]["LICENSE.md"] = "0" * 64
        with self.assertRaisesRegex(SystemExit, "not the pinned source.*LICENSE.md"):
            hexapla.build(self.source, self.tmp / "refused", source=pin, books=BOOKS)

    def test_correction_from_the_scan_changes_the_translator(self):
        self.assertEqual(self.readings("2CH.17.6.2")[0][0], "theodotion")  # as transcribed: Θ΄.[?]
        real = {k: v for k, v in hexapla.read_json("corrections.json").items() if k.startswith("2CH ")}
        work = self.compile("corrected", corrections=real)
        self.assertEqual(self.readings("2CH.17.6.2", {e["key"]: e for e in work.entries})[0], ("septuagint", "καὶ ἐξῆρε."))
        real["2CH 17:6#1"][0]["from"] = "not there"
        with self.assertRaisesRegex(SystemExit, "no longer reads"):
            self.compile("stale", corrections=real)

    def test_only_checked_readings_are_verified_and_unsettled_ones_are_set_apart(self):
        self.assertFalse(any(r["verified"] for r in self.jsonl("hexapla.jsonl")))
        match = {"id": "JOS.3.16.3.4", "translator": "symmachus", "text": "ἀπὸ Ἀδόμ.", "result": "match"}
        open_ = {"id": "GEN.1.4.1.2", "translator": "aquila", "text": "σὺν τὸ φῶς.", "result": "unresolved"}
        self.compile("checked", checks=[match, open_])
        shown = self.jsonl("hexapla.jsonl", "checked")
        self.assertEqual([r["id"] for r in shown if r["verified"]], ["JOS.3.16.3.4"])
        self.assertNotIn("GEN.1.4.1.2", {r["id"] for r in shown})
        self.assertEqual([r["id"] for r in self.jsonl("isolated.jsonl", "checked")], ["GEN.1.4.1.2"])
        for bad, message in (({"text": "ἀπὸ Ἀδάμ."}, "has changed"), ({"id": "JOS.9.9.9.9"}, "no reading")):
            with self.assertRaisesRegex(SystemExit, message):
                self.compile("bad-" + message.replace(" ", "-"), checks=[{**match, **bad}])


class Records(unittest.TestCase):
    def test_scan_checks_cover_what_they_should(self):
        checks = hexapla.read_json("checks.json")["checks"]
        self.assertGreaterEqual(sum(c["result"] != "unresolved" for c in checks), 30)
        law, writings = set("GEN EXO LEV NUM DEU".split()), set("PSA PRO JOB SNG RUT LAM ECC EST DAN EZR NEH 1CH 2CH".split())
        part = {c["id"]: "law" if c["id"][:3] in law else "writings" if c["id"][:3] in writings else "prophets" for c in checks}
        self.assertLessEqual({(p, t) for p in ("law", "prophets", "writings") for t in hexapla.THREE},
                             {(part[c["id"]], c["translator"]) for c in checks})
        self.assertEqual({re.search(r"origenhexapla0(\d)", s)[1] for c in checks for s in c["scan"]}, {"1", "2"})

    def test_verse_table_is_the_hebrew_numbering(self):
        lengths = hexapla.chapter_lengths()
        self.assertEqual((len(lengths), lengths[1][8], lengths[1][20], lengths[4][5]), (39, 28, 23, 30))
        self.assertEqual((len(lengths[15]), len(lengths[25])), (4, 3))  # Joel and Malachi


if __name__ == "__main__":
    unittest.main()
