import json
import lzma
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools/hebrew-dictionary"), str(ROOT / "integrity"), str(ROOT / "tools")]
import build_catalog  # noqa: E402
import check  # noqa: E402
import compile_dictionary as dictionary  # noqa: E402
import derive  # noqa: E402
import readers  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/hebrew-dictionary/dataset.json"  # a few whole records of the dataset: {file: its records}
LABEL = "Simplified definition written by AI from Metzudat Zion's explanation. These are not his words."


class HebrewDictionary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp, files = Path(tmp.name), {}
        cls.dist = cls.tmp / "dist"
        for name, records in json.loads(FIXTURE.read_text(encoding="utf-8")).items():
            path = cls.dist / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
            files[name] = dictionary.sha256(path.read_bytes())
        cls.sources = {"revision": json.loads((ROOT / "tools/hebrew-dictionary/sources.json").read_text(encoding="utf-8"))["revision"], "files": files}
        cls.rows, cls.packs, cls.release = {}, {}, {}
        for release, packs in dictionary.RELEASES.items():
            cls.rows[release] = dictionary.build(cls.dist, cls.tmp / release, release, sources=cls.sources)
            for name in packs:
                path = cls.tmp / (name + ".sqlite")
                path.write_bytes(lzma.decompress((cls.tmp / release / (name + ".sqlite.xz")).read_bytes()))
                cls.packs[name], cls.release[name] = path, release

    def all(self, sql, pack="hebrew-dictionary"):
        with closing(sqlite3.connect(self.packs[pack])) as db:
            return db.execute(sql).fetchall()

    def problems(self, pack, change=None):
        """What the gate says of a pack, after `change` was done to a copy of it."""
        path = self.tmp / "changed.sqlite"
        path.write_bytes(self.packs[pack].read_bytes())
        with closing(sqlite3.connect(path)) as db:
            db.execute(change or "SELECT 1")
            db.commit()
        expected = derive.DERIVED[self.release[pack]](self.dist, ROOT)[pack]
        with check.unpacked(path) as opened:
            found = list(readers.records("hebrew-dictionary", opened))
        return expected.take(found) + derive.compare(expected, found)

    def test_every_simplified_definition_says_that_ai_wrote_it(self):
        rows = self.all("SELECT label, method, maker FROM simplified")
        self.assertEqual(set(rows), {(LABEL, "ai-generated", "Claude (AI)")})
        self.assertEqual(self.all("SELECT value FROM meta WHERE key = 'simplified_label'"), [(LABEL,)])

    def test_his_words_stand_unchanged_beside_the_two_corrected_definitions(self):
        given = {r["id"]: r for records in json.loads(FIXTURE.read_text(encoding="utf-8")).values() for r in records if r["table"] == "sense"}
        rows = self.all("SELECT s.id, s.definition, s.wordings, p.text FROM sense s JOIN simplified p ON p.sense = s.id")
        self.assertEqual({r[0]: r[1:3] for r in rows}, {k: (v["definition"], v["glosses"]) for k, v in given.items()})
        text = {r[0].split("@")[0].split(":")[1].rsplit(".", 1)[0]: r[3] for r in rows}
        self.assertIn("לָבוֹא בַּמִּשְׁפָּט", text["ISA.66.16"])   # was "to argue"
        self.assertIn("שֶׁלֹּא שָׂם לִבּוֹ", text["EZR.4.22"])         # was "error"

    def test_the_targum_to_chronicles_is_in_the_open_pack_with_its_credit(self):
        self.assertTrue(self.all("SELECT 1 FROM rendering WHERE version = 'targum-chronicles'"))
        self.assertEqual(self.all("SELECT license, attribution FROM source WHERE id = 'sefaria-targum-chronicles'"), [
            ("Public Domain", "Pulled from Sefaria.org, which labels this edition Public Domain. Sefaria names Hebrew Wikisource as its source.")])
        for notice in ("ATTRIBUTION.md", "LICENSES.txt"):
            self.assertRegex(" ".join((self.tmp / "hebrew-dictionary" / notice).read_text(encoding="utf-8").split()), "pulled from Sefaria.org, which labels this edition Public Domain[;.] Sefaria names Hebrew Wikisource as its source")

    def test_share_alike_renderings_have_a_pack_of_their_own(self):
        self.assertEqual(self.all("SELECT DISTINCT version FROM rendering", "hebrew-dictionary-onkelos"), [("onkelos",)])
        self.assertFalse(self.all("SELECT 1 FROM rendering WHERE license LIKE '%SA%'"))

    def test_the_septuagint_layer_stays_whole_with_an_honest_note_and_a_release_of_its_own(self):
        given = [r["id"] for records in json.loads(FIXTURE.read_text(encoding="utf-8")).values() for r in records if r["table"] == "rendering" and r["text"] == "lxx"]
        self.assertTrue(given)
        self.assertEqual(sorted(given), [i for i, in self.all("SELECT id FROM rendering ORDER BY id", "hebrew-dictionary-septuagint")])
        self.assertTrue(self.all("SELECT 1 FROM source WHERE id = 'lxx-morph'", "hebrew-dictionary-septuagint"))
        self.assertFalse(self.all("SELECT 1 FROM source WHERE id = 'lxx-morph'"))
        for notice in ("ATTRIBUTION.md", "LICENSES.txt"):
            text = (self.tmp / "hebrew-dictionary-septuagint" / notice).read_text(encoding="utf-8")
            self.assertIn("lxx-morph/issues/1", text)
            self.assertRegex(text, "(?i)not settled")

    def test_the_gate_passes_the_pack_and_sees_every_kind_of_change(self):
        for pack in self.packs:
            self.assertEqual(self.problems(pack), [])
        for change in ("UPDATE simplified SET label = 'Definition'", "UPDATE simplified SET maker = 'Metzudat Zion'", "UPDATE simplified SET text = text || ' '",
                       "DELETE FROM simplified", "UPDATE sense SET definition = 'x'", "DELETE FROM rendering WHERE version = 'targum-chronicles'",
                       "UPDATE source SET attribution = '' WHERE id = 'sefaria-targum-chronicles'", "UPDATE meta SET value = '' WHERE key = 'simplified_label'", "DELETE FROM explains", "DELETE FROM fits", "UPDATE entry SET lemma = 'x'"):
            self.assertTrue(self.problems("hebrew-dictionary", change), change)

    def test_the_catalog_reads_how_it_was_made_and_from_what(self):
        facts = build_catalog.pack_facts(self.tmp / "hebrew-dictionary/hebrew-dictionary.sqlite.xz")
        self.assertEqual({r["id"] for r in facts["source_rows"]} >= {"sefaria-metzudat-zion", "sefaria-targum-chronicles", "macula"}, True)
        self.assertNotIn("unstated", facts["links"])
        self.assertTrue(facts["links"]["automatic"])

    def test_the_same_sources_give_the_same_bytes_and_others_are_refused(self):
        for release, rows in self.rows.items():
            self.assertEqual(dictionary.build(self.dist, self.tmp / "two" / release, release, sources=self.sources), rows)
        wrong = dict(self.sources, files=dict.fromkeys(self.sources["files"], "0" * 64))
        with self.assertRaises(SystemExit):
            dictionary.build(self.dist, self.tmp / "three", "hebrew-dictionary", sources=wrong)


if __name__ == "__main__":
    unittest.main()
