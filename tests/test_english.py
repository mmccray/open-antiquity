"""The compiler of the two English Bibles: exact words, verse numbers, word links, licenses. The fixture is a few real verses.

Excerpts, all public domain: Berean Standard Bible and its translation tables, https://berean.bible; King James Version,
eBible.org eng-kjv2006. miqra.json holds the tables' own Hebrew and Greek words under Miqra's verse numbers.
"""
import csv
import io
import json
import lzma
import re
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path

from support import HERE, ROOT
sys.path.insert(0, str(ROOT / "tools/english"))
import align  # noqa: E402
import build_catalog  # noqa: E402
import compile_english as english  # noqa: E402
import oalib  # noqa: E402
import usfm  # noqa: E402
import verses as vs  # noqa: E402

FIXTURE = HERE / "fixtures/english"
SOURCES = json.loads((ROOT / "tools/english/sources.json").read_text(encoding="utf-8"))


def raw_books(folder):
    return {p.stem: p.read_bytes().decode("utf-8") for p in sorted((FIXTURE / folder).glob("???.txt")) if p.stem.isupper()}


def zipped(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return out.getvalue()


def lay_out(tmp):
    """The fixture as the downloads are, and sources.json with the checksums of these small files."""
    bsb = FIXTURE / "bsb"
    data = {"bsb.txt": (bsb / "bsb.txt").read_bytes(), "bsb_tables.tsv": (bsb / "bsb_tables.tsv").read_bytes(),
            "bsb_usfm.zip": zipped({c + ".usfm": t for c, t in raw_books("bsb").items()}),
            "eng-kjv2006_usfm.zip": zipped({c + ".usfm": t for c, t in raw_books("kjv").items()}),
            "eng-kjv2006_vpl.zip": zipped({"eng-kjv2006_vpl.txt": (FIXTURE / "kjv/vpl.txt").read_text(encoding="utf-8")})}
    sources = json.loads(json.dumps(SOURCES))
    for name in ("bsb", "kjv"):
        (tmp / name).mkdir()
        for f in sources[name]["files"]:
            (tmp / name / f["file"]).write_bytes(data[f["file"]])
            f["sha256"], f["size"] = english.sha256(data[f["file"]]), len(data[f["file"]])
    miqra = json.loads((FIXTURE / "miqra.json").read_text(encoding="utf-8"))
    paths = []
    for file, first, wanted in (("tanakh", 1, lambda b: b < 100), ("greek", 0, lambda b: b >= 100), ("hebrew-nt", 0, lambda b: b >= 100)):
        paths.append(tmp / file)
        with closing(sqlite3.connect(paths[-1])) as c:
            c.execute("CREATE TABLE verses (book_id, chapter, verse_num, text)")
            for ref, text in miqra.items():
                k = vs.read_ref(ref)
                if wanted(k // 1000000):
                    c.execute("INSERT INTO verses VALUES (?,?,?,?)", (k // 1000000 + first, k // 1000 % 1000, k % 1000, text))
            c.commit()
    return sources, english.Miqra(*paths)


class Packs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = Path(tmp.name)
        preset, english.PRESET = english.PRESET, 0
        cls.addClassCleanup(setattr, english, "PRESET", preset)
        cls.sources, cls.miqra = lay_out(cls.tmp)
        cls.out = cls.tmp / "one"
        cls.report = cls.compile(cls.out)
        cls.db = {}
        for name in ("bsb", "kjv"):
            path = cls.tmp / (name + ".sqlite")
            path.write_bytes(lzma.decompress((cls.out / (name + "-v1") / (name + ".sqlite.xz")).read_bytes()))
            cls.db[name] = sqlite3.connect(path)
            cls.addClassCleanup(cls.db[name].close)

    @classmethod
    def compile(cls, out, **more):
        return english.build(cls.tmp / "bsb", cls.tmp / "kjv", cls.miqra, out, sources=cls.sources, **more)

    def all(self, name, sql, *args):
        return self.db[name].execute(sql, args).fetchall()

    def text(self, name, ref):
        return self.all(name, "SELECT text FROM verse WHERE id = ?", vs.read_ref(ref))[0][0]

    def map(self, name, ref):
        """[(Miqra's verse, the English that is it, title)], and the relation."""
        text = self.text(name, ref)
        rows = self.all(name, "SELECT miqra, start, end, title, relation FROM map WHERE verse = ? ORDER BY n", vs.read_ref(ref))
        self.assertEqual(len({r[4] for r in rows}), 1)
        return [(vs.ref(m) if m is not None else None, None if a is None else text[a:b], t) for m, a, b, t, _ in rows], rows[0][4]

    # -- the words

    def test_every_word_and_sign_of_the_bsb_is_kept(self):
        rows = (FIXTURE / "bsb/bsb.txt").read_text(encoding="utf-8").splitlines()[3:]
        self.assertEqual([t for t, in self.all("bsb", "SELECT v.text FROM verse v JOIN book b ON b.id = v.id / 1000000 ORDER BY b.place, v.id")],
                         [r.partition("\t")[2].strip() for r in rows if r.strip()])
        self.assertIn("“Let there be light,”", self.text("bsb", "GEN 1:3"))
        self.assertIn("the LORD your God", self.text("bsb", "EXO 20:12"))

    def test_every_word_and_sign_of_the_kjv_is_kept(self):
        rows = [r.split(" ", 2)[2].strip() for r in (FIXTURE / "kjv/vpl.txt").read_text(encoding="utf-8").splitlines()]
        kept = [t for t, in self.all("kjv", "SELECT text FROM verse")]
        bare = lambda s: re.sub(r"[\[\]\s]", "", s)  # noqa: E731
        self.assertEqual(sorted(map(bare, kept)), sorted(map(bare, rows)))
        self.assertTrue(self.text("kjv", "JOL 2:28").startswith("¶ And it shall come to pass afterward, that I will pour out my spirit"))

    def test_the_source_files_read_back_whole(self):
        for name in ("bsb", "kjv"):
            for code, raw in raw_books(name).items():
                got = self.all(name, "SELECT usfm FROM piece WHERE book = ? ORDER BY id", vs.BOOKS[code])
                self.assertEqual("".join(x for x, in got), raw, (name, code))

    def test_headings_notes_and_marks_are_kept(self):
        self.assertIn((vs.read_ref("JOL 2:28"), 0, "s1", "I Will Pour Out My Spirit"),
                      self.all("bsb", "SELECT verse, start, marker, text FROM heading"))
        (at, words), = self.all("bsb", "SELECT start, text FROM note WHERE verse = ?", vs.read_ref("JOL 3:1"))
        self.assertEqual(words, "Or restore the fortunes of Judah and Jerusalem")
        self.assertTrue(self.text("bsb", "JOL 3:1")[:at].endswith("captivity,"))
        for name, ref, kind, words in (("bsb", "MAT 17:20", "wj", "“Because you have so little faith,”"), ("kjv", "PSA 3:1", "nd", "LORD"),
                                       ("kjv", "PSA 3:1", "add", "are")):
            text = self.text(name, ref)
            self.assertIn(words, [text[a:b] for a, b in self.all(name, "SELECT start, end FROM span WHERE verse = ? AND kind = ?", vs.read_ref(ref), kind)])

    # -- the numbers

    def test_joel(self):
        for name in ("bsb", "kjv"):
            self.assertEqual(self.map(name, "JOL 2:27")[1], "same")
            for ref, miqra in (("JOL 2:28", "JOL 3:1"), ("JOL 3:1", "JOL 4:1")):
                self.assertEqual(self.map(name, ref), ([(miqra, self.text(name, ref), 0)], "renumbered"))

    def test_malachi(self):
        for name in ("bsb", "kjv"):
            self.assertEqual(self.map(name, "MAL 3:18")[1], "same")
            for ref, miqra in (("MAL 4:1", "MAL 3:19"), ("MAL 4:2", "MAL 3:20")):
                self.assertEqual(self.map(name, ref), ([(miqra, self.text(name, ref), 0)], "renumbered"))

    def test_a_title_that_is_a_verse_of_its_own_in_hebrew(self):
        self.assertEqual(self.map("bsb", "PSA 3:1"), ([
            ("PSA 3:1", "A Psalm of David, when he fled from his son Absalom. ", 1),
            ("PSA 3:2", "O LORD, how my foes have increased! How many rise up against me!", 0)], "split"))
        self.assertEqual(self.map("kjv", "PSA 3:1"), ([
            ("PSA 3:1", "A Psalm of David, when he fled from Absalom his son. ", 1),
            ("PSA 3:2", "LORD, how are they increased that trouble me! many are they that rise up against me.", 0)], "split"))
        for name in ("bsb", "kjv"):
            self.assertEqual(self.map(name, "PSA 3:2")[0][0][0], "PSA 3:3")

    def test_a_title_that_shares_its_verse_in_hebrew(self):
        for name in ("bsb", "kjv"):
            self.assertEqual(self.map(name, "PSA 11:1"), ([("PSA 11:1", self.text(name, "PSA 11:1"), 0)], "same"))

    def test_several_english_verses_in_one_hebrew_verse(self):
        for name in ("bsb", "kjv"):
            self.assertEqual(self.all(name, "SELECT verse % 1000 FROM map WHERE miqra = ? ORDER BY verse", vs.read_ref("EXO 20:13")),
                             [(13,), (14,), (15,), (16,)])
            self.assertEqual(self.map(name, "EXO 20:17"), ([("EXO 20:14", self.text(name, "EXO 20:17"), 0)], "renumbered"))

    def test_an_english_verse_that_ends_elsewhere(self):
        self.assertEqual(self.map("bsb", "1KI 18:33")[1], "same")
        parts, how = self.map("kjv", "1KI 18:33")
        self.assertEqual(([p[0] for p in parts], how), (["1KI 18:33", "1KI 18:34"], "split+joined"))
        self.assertTrue(parts[1][1].startswith("and said, Fill four barrels"))
        self.assertEqual([p[0] for p in self.map("bsb", "3JN 1:14")[0]], ["3JN 1:14", "3JN 1:15"])

    def test_a_verse_that_miqra_does_not_have_is_said_so(self):
        for name, words in (("bsb", ""), ("kjv", "Howbeit this kind goeth not out but by prayer and fasting.")):
            self.assertEqual(self.text(name, "MAT 17:21"), words)
            self.assertEqual(self.map(name, "MAT 17:21"), ([(None, words, 0)], "absent"))
            self.assertEqual(self.report[name]["absent"], ["MAT 17:21"])

    def test_nothing_lost_and_nothing_twice(self):
        for name in ("bsb", "kjv"):
            for k, text in self.all(name, "SELECT id, text FROM verse"):
                parts = self.all(name, "SELECT start, end FROM map WHERE verse = ? ORDER BY n", k)
                self.assertEqual("".join(text[a:b] for a, b in parts), text)
            self.assertEqual(self.report[name]["miqra_verses_without_english"], [])

    def test_differences_are_listed(self):
        rows = (self.out / "english-verses.tsv").read_text(encoding="utf-8").splitlines()
        self.assertIn("bsb\tMAL 4:1\tMAL 3:19\trenumbered\twords", rows)
        self.assertIn("kjv\tMAT 17:21\tnone\tabsent\twords", rows)
        self.assertFalse([r for r in rows if "GEN 1:1\t" in r])

    # -- the words behind the BSB

    def words(self, ref):
        text = self.text("bsb", ref)
        return [(f, None if a is None else text[a:b], w) for w, f, a, b in self.all(
            "bsb", "SELECT w.id, f.word, w.start, w.end FROM word w JOIN form f ON f.id = w.form WHERE w.verse = ? ORDER BY w.id", vs.read_ref(ref))]

    def test_each_word_has_its_english_and_its_place(self):
        words = self.words("GEN 1:1")
        self.assertEqual([align.hebrew_letters(w[0]) for w in words], ["בראשית", "ברא", "אלהים", "את", "השמים", "ואת", "הארץ"])
        self.assertEqual([w[1] for w in words][:3], ["In the beginning", "created", "God"])
        links = self.all("bsb", "SELECT miqra, place, part, word, how FROM link WHERE miqra = 1001 ORDER BY place, part")
        self.assertEqual(links, [(1001, n, 0, w[2], "same") for n, w in enumerate(words)])

    def test_words_joined_by_a_maqaf_have_a_part_each(self):
        self.assertEqual(self.all("bsb", "SELECT place, part FROM link WHERE miqra = 1003 ORDER BY place, part"),
                         [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (4, 1)])

    def test_a_word_written_one_way_and_read_another(self):
        how = self.all("bsb", "SELECT place, word, how FROM link WHERE miqra = 8017 AND word IN (SELECT word FROM link WHERE how = 'pair')")
        self.assertEqual(sorted(h for _, _, h in how), ["pair", "same"])
        self.assertEqual(len({w for _, w, _ in how}), 1)

    def test_words_follow_their_verse_to_its_hebrew_number(self):
        for ref, miqra in (("MAL 4:1", "MAL 3:19"), ("JOL 2:28", "JOL 3:1")):
            self.assertEqual({vs.ref(m) for m, in self.all(
                "bsb", "SELECT l.miqra FROM link l JOIN word w ON w.id = l.word WHERE w.verse = ?", vs.read_ref(ref))}, {miqra})

    def test_every_row_of_the_tables_is_kept_once(self):
        with open(FIXTURE / "bsb/bsb_tables.tsv", encoding="utf-8", newline="") as f:
            rows = [r for r in list(csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE))[1:] if r[5].strip() or r[18].strip()]
        self.assertEqual(sorted(w for w, in self.all("bsb", "SELECT f.word FROM word w JOIN form f ON f.id = w.form")), sorted(r[5].strip() for r in rows))
        self.assertEqual(sorted(e for e, in self.all("bsb", "SELECT english FROM word")), sorted(r[18].strip() for r in rows))
        self.assertEqual((self.report["bsb"]["cells_without_a_place"], self.report["bsb"]["english_without_a_cell"]), ([], []))

    def test_the_kjv_has_no_word_links(self):
        tables = {n for n, in self.all("kjv", "SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertIn("map", tables)
        self.assertFalse(tables & {"word", "link", "form", "parsing"})

    # -- names, licenses, files

    def test_actual_names(self):
        for name, title in (("bsb", "Berean Standard Bible"), ("kjv", "King James Version")):
            self.assertEqual(dict(self.all(name, "SELECT key, value FROM meta"))["title"], title)
            manifest = json.loads((self.out / (name + "-v1") / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual([p["title"] for p in manifest["packs"]], [title])
            for p in (ROOT / "tools/english/release" / name).iterdir():
                self.assertNotIn("english bible", p.read_text(encoding="utf-8").lower())

    def test_licenses_and_sources_are_recorded(self):
        for name in ("bsb", "kjv"):
            meta = dict(self.all(name, "SELECT key, value FROM meta"))
            self.assertEqual(meta["text_license"], "Public domain")
            self.assertEqual(oalib.license_ids(meta["license"]), ["Public-Domain", "CC-BY-SA-4.0"])
            self.assertEqual(self.all(name, "SELECT file, sha256, license FROM source ORDER BY file"),
                             sorted((f["file"], f["sha256"], "Public domain") for f in self.sources[name]["files"]))
            for f in SOURCES[name]["files"]:
                self.assertRegex(f["sha256"], r"^[0-9a-f]{64}$")
                self.assertRegex(f["retrieved"], r"^\d{4}-\d\d-\d\d$")
                self.assertTrue(f["url"].startswith("https://"))
            self.assertTrue(all(p["quotes"] and p["url"] and p["sha256"] for p in SOURCES[name]["license_pages"]))
            for notice in ("ATTRIBUTION.md", "LICENSES.txt"):
                self.assertEqual((self.out / (name + "-v1") / notice).read_bytes(), (ROOT / "tools/english/release" / name / notice).read_bytes())
        self.assertIn("United Kingdom", (ROOT / "tools/english/release/kjv/LICENSES.txt").read_text(encoding="utf-8"))
        self.assertIn("letters patent", dict(self.all("kjv", "SELECT key, value FROM meta"))["united_kingdom"])

    def test_checksums_of_the_release(self):
        for name in ("bsb", "kjv"):
            folder = self.out / (name + "-v1")
            row, = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["packs"]
            packed = (folder / row["file"]).read_bytes()
            self.assertEqual((row["sha256"], row["size"]), (english.sha256(packed), len(packed)))
            self.assertEqual((row["unpacked_sha256"], row["unpacked"]), (english.sha256(lzma.decompress(packed)), len(lzma.decompress(packed))))
            table = (folder / "manifest.tsv").read_bytes()
            pointer = json.loads((self.out / "pointers" / (name + ".json")).read_text(encoding="utf-8"))
            self.assertEqual((pointer["channel"], pointer["manifest_size"], pointer["manifest_sha256"]), (name, len(table), english.sha256(table)))

    def test_two_runs_give_the_same_bytes_and_each_pack_can_be_made_alone(self):
        self.compile(self.tmp / "two")
        files = [p.relative_to(self.out) for p in self.out.rglob("*") if p.is_file()]
        self.assertEqual(len(files), 14)
        for p in files:
            self.assertEqual((self.out / p).read_bytes(), (self.tmp / "two" / p).read_bytes(), p)
        for only, other in (("bsb", "kjv"), ("kjv", "bsb")):
            self.compile(self.tmp / only / "alone", only=only)
            self.assertEqual((self.tmp / only / "alone" / (only + "-v1/manifest.tsv")).read_bytes(), (self.out / (only + "-v1/manifest.tsv")).read_bytes())
            self.assertFalse((self.tmp / only / "alone" / (other + "-v1")).exists())

    def test_facts_for_the_catalog(self):
        for name, links in (("bsb", True), ("kjv", True)):
            found = build_catalog.database_facts(self.db[name])
            self.assertEqual((found["books"], found["verses"]), (8, len(self.all(name, "SELECT id FROM verse"))))
            self.assertEqual(found["source_rows"][0]["license"], "Public-Domain")
            self.assertGreater(found["links"]["automatic"], 0)
        self.assertEqual(build_catalog.database_facts(self.db["kjv"])["links"]["ai"],
                         sum(len(vs.read_table((ROOT / "tools/english/kjv-verses.tsv").read_text(encoding="utf-8")).get(k, ()))
                             for k, in self.all("kjv", "SELECT id FROM verse")))


class Refusals(unittest.TestCase):
    def test_another_file_under_the_same_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in SOURCES["bsb"]["files"]:
                (Path(tmp) / f["file"]).write_bytes(b"another edition")
            with self.assertRaisesRegex(SystemExit, "is not the file pinned"):
                english.pinned(tmp, SOURCES["bsb"]["files"])

    def test_markers_not_known(self):
        for text in ("\\id GEN\n\\c 1\n\\zz words\n", "\\id GEN\n\\c 1\n\\p \\v 1 a \\zz b\\zz*\n", "\\id GEN\n\\c 1\n\\p \\v 1 a \\add b\n",
                     "\\id GEN\n\\c 1\n\\p \\v 2 a\n\\v 1 b\n"):
            with self.assertRaises(usfm.UsfmError):
                usfm.parse(text)

    def test_other_words_in_the_plain_text(self):
        text = english.Text([usfm.parse("\\id GEN\n\\h Genesis\n\\c 1\n\\p \\v 1 In the beginning\n")])
        with self.assertRaisesRegex(SystemExit, "other words"):
            text.reword({1001 - 0: "In a beginning"})

    def test_a_kjv_verse_that_has_not_been_read(self):
        class One:
            words, titles = {1001: "a b"}, {}
        parts = [vs.Part(1001, 0, 1, "words"), vs.Part(1002, 1, 3, "words")]
        with self.assertRaisesRegex(SystemExit, "to be read"):
            english.kjv_map(One, {1001: parts}, {}, [], {}, None)

    def test_parts_that_are_not_the_whole_verse(self):
        with self.assertRaisesRegex(ValueError, "not the whole verse"):
            vs.check({1001: "a b"}, {1001: [vs.Part(1001, 0, 2, "words")]})
        with self.assertRaisesRegex(ValueError, "without an entry"):
            vs.check({1001: "a b"}, {})


class Small(unittest.TestCase):
    def test_strongs_numbers_are_taken_off_and_nothing_else(self):
        self.assertEqual(usfm.without_word_tags('\\v 1 \\w In|strong="H7225"\\w* the \\nd \\+w LORD|strong="H3068"\\+w*\\nd*, \\add is\\add*'),
                         "\\v 1 In the \\nd LORD\\nd*, \\add is\\add*")
        with self.assertRaises(usfm.UsfmError):
            usfm.without_word_tags("\\w In\\w*")

    def test_plain_text_wins_over_a_slip_and_places_follow(self):
        text = english.Text([usfm.parse("\\id GEN\n\\h Genesis\n\\c 1\n\\p \\v 1 say \\wj goodbye\\wj* .\\f + \\fr 1:1 \\ft Note\\f* Then go.\n")])
        text.reword({1001: "say goodbye. Then go."})
        self.assertEqual(text.words[1001], "say goodbye. Then go.")
        self.assertEqual([text.words[1001][a:b] for a, b, _ in text.spans[1001]], ["goodbye"])
        self.assertEqual(text.words[1001][:text.notes[1001][0][0]], "say goodbye.")
        self.assertEqual(text.respelled[1001], ("say goodbye . Then go.", "say goodbye. Then go."))

    def test_words_that_only_look_alike_do_not_make_a_verse(self):
        self.assertEqual(vs.from_words("a b c", [(1001, (0, 1)), (None, (2, 3)), (None, (4, 5))]), [])

    def test_mixed_verses_have_no_places(self):
        parts = vs.from_words("a b c", [(1001, (0, 1)), (1002, (2, 3)), (1001, (4, 5))])
        self.assertEqual([tuple(p) for p in parts], [(1001, None, None, "words"), (1002, None, None, "words")])

    def test_the_table_of_verses_read(self):
        table = vs.read_table((ROOT / "tools/english/kjv-verses.tsv").read_text(encoding="utf-8"))
        said = (ROOT / "tools/english/release/kjv/ATTRIBUTION.md").read_text(encoding="utf-8")
        self.assertIn("read %d verses" % len(table), said)


class IntegrityGate(unittest.TestCase):
    """The English integrity reader catches dropped, relabeled, and reworded records."""

    def test_dropped_or_changed_records_fail(self):
        sys.path.insert(0, str(ROOT / "integrity"))
        import check  # noqa: E402
        import gate  # noqa: E402
        import readers  # noqa: E402
        check.Gate(ROOT)
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            sources, miqra = lay_out(tmp)
            out = tmp / "out"
            english.build(tmp / "bsb", tmp / "kjv", miqra, out, sources=sources, read=None)
            with check.unpacked(out / "bsb-v1/bsb.sqlite.xz") as db_path:
                baseline = gate.finished(gate.summary(readers.records("english", db_path)))
                self.assertEqual(gate.differences("bsb", baseline, baseline), [])

                def mutate(sql, expected_msg):
                    copy = tmp / "mutated.sqlite"
                    copy.write_bytes(db_path.read_bytes())
                    with closing(sqlite3.connect(copy)) as con:
                        con.execute(sql)
                        con.commit()
                    after = gate.finished(gate.summary(readers.records("english", copy)))
                    diffs = gate.differences("bsb", baseline, after)
                    self.assertTrue(any(expected_msg in d for d in diffs), f"{expected_msg!r} not in {diffs}")

                mutate("DELETE FROM verse WHERE id = (SELECT MIN(id) FROM verse)", "some were dropped")
                mutate("UPDATE verse SET text = 'changed words' WHERE id = (SELECT MIN(id) FROM verse)", "words of its text are not those of its sources")
                mutate("UPDATE word SET language = 'arc' WHERE id = (SELECT MIN(id) FROM word)", "language =")


if __name__ == "__main__":
    unittest.main()
