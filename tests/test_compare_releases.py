"""Offline fixture tests for tools/compare_releases.py."""
import csv
import io
import json
import lzma
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import compare_releases as cr  # noqa: E402
import oalib as oa  # noqa: E402


def _make_linked_db(path, *, rows_word, rows_tag, rows_tagged, rows_source, rows_made):
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE source (id TEXT PRIMARY KEY, title TEXT, author TEXT, license TEXT, license_url TEXT, url TEXT, version TEXT, credit TEXT, changes TEXT);
        CREATE TABLE text (id TEXT PRIMARY KEY, title TEXT, kind TEXT, language TEXT, license TEXT, source TEXT);
        CREATE TABLE made (id INTEGER PRIMARY KEY, source TEXT, claimant TEXT, maker TEXT, method TEXT, license TEXT);
        CREATE TABLE word (id INTEGER PRIMARY KEY, macula TEXT, verse INTEGER, word INTEGER, part INTEGER);
        CREATE TABLE passage (id INTEGER PRIMARY KEY, ref TEXT, text TEXT, verse INTEGER, parent INTEGER, heading TEXT, body TEXT);
        CREATE TABLE tag (id INTEGER PRIMARY KEY, ref TEXT, kind TEXT, label TEXT, about TEXT);
        CREATE TABLE entry (id INTEGER PRIMARY KEY, ref TEXT, binyan TEXT, pos TEXT, lemma TEXT, strong TEXT);
        CREATE TABLE sense (id INTEGER PRIMARY KEY, ref TEXT, source TEXT, gloss TEXT, about TEXT, entry INTEGER);
        CREATE TABLE version (text TEXT, verse INTEGER, words TEXT);
        CREATE TABLE renders (word INTEGER, text TEXT, verse INTEGER, places TEXT, sure TEXT, made INTEGER);
        CREATE TABLE part (id INTEGER PRIMARY KEY, word INTEGER, form TEXT, entry INTEGER, about TEXT);
        CREATE TABLE fits (part INTEGER, sense INTEGER, sure TEXT, made INTEGER, quote TEXT);
        CREATE TABLE usual (entry INTEGER, side TEXT, rendering TEXT, n INTEGER);
        CREATE TABLE comments (passage INTEGER, word INTEGER, sure TEXT, made INTEGER);
        CREATE TABLE cites (passage INTEGER, verse INTEGER, sure TEXT, made INTEGER);
        CREATE TABLE tagged (word INTEGER, tag INTEGER, sure TEXT, made INTEGER);
        CREATE TABLE leads (tag INTEGER, passage INTEGER, target INTEGER, made INTEGER);
    """)
    con.executemany("INSERT INTO source VALUES (?,?,?,?,?,?,?,?,?)", rows_source)
    con.executemany("INSERT INTO made VALUES (?,?,?,?,?,?)", rows_made)
    con.executemany("INSERT INTO word VALUES (?,?,?,?,?)", rows_word)
    con.executemany("INSERT INTO tag VALUES (?,?,?,?,?)", rows_tag)
    con.executemany("INSERT INTO tagged VALUES (?,?,?,?)", rows_tagged)
    con.commit()
    con.close()


def _make_philo_db(path, *, works, sections, citations, doubtful):
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE work (id INTEGER PRIMARY KEY, key TEXT, title TEXT);
        CREATE TABLE section (id INTEGER PRIMARY KEY, key TEXT, text TEXT, rank INTEGER, book TEXT, label TEXT);
        CREATE TABLE citation (section INTEGER, verse INTEGER, kind TEXT, confidence TEXT);
        CREATE TABLE doubtful (key TEXT, sections TEXT, said TEXT, reason TEXT, kind TEXT);
    """)
    con.executemany("INSERT INTO work VALUES (?,?,?)", works)
    con.executemany("INSERT INTO section VALUES (?,?,?,?,?,?)", sections)
    con.executemany("INSERT INTO citation VALUES (?,?,?,?)", citations)
    con.executemany("INSERT INTO doubtful VALUES (?,?,?,?,?)", doubtful)
    con.commit()
    con.close()


def _make_english_db(path, *, verses, maps):
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE source (file TEXT, license TEXT, title TEXT, url TEXT, retrieved TEXT, sha256 TEXT, credit TEXT, used_for TEXT);
        CREATE TABLE meta (key TEXT, value TEXT);
        CREATE TABLE book (id INTEGER, code TEXT, place INTEGER, name TEXT, title TEXT);
        CREATE TABLE piece (id INTEGER, book INTEGER, usfm TEXT);
        CREATE TABLE verse (id INTEGER, text TEXT);
        CREATE TABLE heading (id INTEGER, verse INTEGER, marker TEXT, text TEXT);
        CREATE TABLE note (id INTEGER, verse INTEGER, ref TEXT, text TEXT, usfm TEXT);
        CREATE TABLE line (verse INTEGER, start INTEGER, n INTEGER, marker TEXT);
        CREATE TABLE span (verse INTEGER, start INTEGER, end INTEGER, kind TEXT);
        CREATE TABLE map (verse INTEGER, n INTEGER, relation TEXT, basis TEXT, title TEXT, miqra INTEGER, start INTEGER, end INTEGER);
    """)
    con.execute("INSERT INTO book VALUES (1, 'GEN', 1, 'Genesis', 'Genesis')")
    con.executemany("INSERT INTO verse VALUES (?,?)", verses)
    con.executemany("INSERT INTO map VALUES (?,?,?,?,?,?,?,?)", maps)
    con.commit()
    con.close()


def _make_rashi_db(path, *, comments):
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE edition (id INTEGER PRIMARY KEY, title TEXT, license TEXT);
        CREATE TABLE book (id INTEGER PRIMARY KEY, hebrew_edition INTEGER, english_edition INTEGER);
        CREATE TABLE comment (id INTEGER PRIMARY KEY, lead TEXT, heading TEXT, body TEXT, english TEXT, english_heading TEXT);
    """)
    con.execute("INSERT INTO edition VALUES (1, 'Sefaria Rashi', 'Public-Domain')")
    con.execute("INSERT INTO book VALUES (1, 1, 1)")
    con.executemany("INSERT INTO comment VALUES (?,?,?,?,?,?)", comments)
    con.commit()
    con.close()


def _write_manifest(folder, rows):
    cols = ["id", "title", "file", "url", "sha256", "size", "unpacked_sha256", "unpacked", "license"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE)
    w.writeheader()
    for r in rows:
        w.writerow(r)
    (folder / "manifest.tsv").write_text(buf.getvalue(), encoding="utf-8")


class CompareReleasesTests(unittest.TestCase):
    def test_split_packs_categories_flags_duplicates_and_determinism(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            old_dir = tmp / "old"
            new_dir = tmp / "new"
            old_dir.mkdir()
            new_dir.mkdir()

            # Old has 2 split packs: linked-gen.sqlite.xz and linked-exo.sqlite
            gen_old = tmp / "linked-gen-old.sqlite"
            _make_linked_db(
                gen_old,
                rows_source=[("s1", "Src 1", "Author", "CC-BY-4.0", "", "https://example.org", "v1", "Credit", "")],
                rows_made=[
                    (1, "s1", "Jesus", "Miqra", "human", "CC-BY-SA-4.0"),
                    (2, "s1", "", "Auto", "ai", "CC-BY-SA-4.0"),
                ],
                rows_word=[
                    (1, "o01001001001", 1001001, 1, 1),
                    (2, "o01001001002", 1001001, 2, 1),  # will be removed in new
                ],
                rows_tag=[
                    (1, "speaker:jesus", "speaker", "Jesus", "Speaker attribution"),
                ],
                rows_tagged=[
                    (1, 1, "1", 1),
                    (2, 1, "1", 2),
                ],
            )
            gen_xz = old_dir / "linked-gen.sqlite.xz"
            gen_xz.write_bytes(lzma.compress(gen_old.read_bytes()))

            exo_old = old_dir / "linked-exo.sqlite"
            _make_linked_db(
                exo_old,
                rows_source=[("s1", "Src 1", "Author", "CC-BY-4.0", "", "https://example.org", "v1", "Credit", "")],
                rows_made=[(1, "s1", "Moses", "Miqra", "human", "CC-BY-SA-4.0")],
                rows_word=[(1, "o02001001001", 2001001, 1, 1)],
                rows_tag=[(1, "speaker:moses", "speaker", "Moses", "Speaker")],
                rows_tagged=[(1, 1, "1", 1)],
            )

            _write_manifest(old_dir, [
                {
                    "id": "linked-gen", "title": "Gen", "file": "linked-gen.sqlite.xz",
                    "url": "https://example.org/linked-gen.sqlite.xz",
                    "sha256": oa.sha256_file(gen_xz), "size": gen_xz.stat().st_size,
                    "unpacked_sha256": oa.sha256_file(gen_old), "unpacked": "linked-gen.sqlite",
                    "license": "CC BY-SA 4.0",
                },
                {
                    "id": "linked-exo", "title": "Exo", "file": "linked-exo.sqlite",
                    "url": "https://example.org/linked-exo.sqlite",
                    "sha256": oa.sha256_file(exo_old), "size": exo_old.stat().st_size,
                    "unpacked_sha256": oa.sha256_file(exo_old), "unpacked": "linked-exo.sqlite",
                    "license": "CC BY-SA 4.0",
                },
            ])

            # New has:
            # - source s1 license changed CC-BY-4.0 -> CC-BY-SA-4.0
            # - word o01001001002 removed (unexplained-drop)
            # - word o01001001003 added
            # - speaker tag relabeled & uncertainty changed (sure "1" -> "0", claimant "Jesus" -> "Speaker")
            # - ambiguous duplicate word id in exo (two rows with same macula)
            gen_new = new_dir / "linked-gen.sqlite"
            _make_linked_db(
                gen_new,
                rows_source=[("s1", "Src 1", "Author", "CC-BY-SA-4.0", "", "https://example.org", "v2", "Credit", "")],
                rows_made=[
                    (1, "s1", "Speaker", "Miqra", "ai", "CC-BY-SA-4.0"),
                ],
                rows_word=[
                    (1, "o01001001001", 1001001, 1, 1),
                    (3, "o01001001003", 1001001, 3, 1),
                ],
                rows_tag=[
                    (1, "speaker:jesus", "speaker", "Speaker", "Speaker attribution updated"),
                ],
                rows_tagged=[
                    (1, 1, "0", 1),
                ],
            )
            exo_new = new_dir / "linked-exo.sqlite"
            _make_linked_db(
                exo_new,
                rows_source=[("s1", "Src 1", "Author", "CC-BY-SA-4.0", "", "https://example.org", "v2", "Credit", "")],
                rows_made=[(1, "s1", "Moses", "Miqra", "human", "CC-BY-SA-4.0")],
                rows_word=[
                    (1, "o02001001001", 2001001, 1, 1),
                    (2, "o02001001001", 2001001, 2, 1),  # ambiguous duplicate macula!
                ],
                rows_tag=[(1, "speaker:moses", "speaker", "Moses", "Speaker")],
                rows_tagged=[(1, 1, "1", 1)],
            )
            _write_manifest(new_dir, [
                {
                    "id": "linked-gen", "title": "Gen", "file": "linked-gen.sqlite",
                    "url": "https://example.org/linked-gen.sqlite",
                    "sha256": oa.sha256_file(gen_new), "size": gen_new.stat().st_size,
                    "unpacked_sha256": oa.sha256_file(gen_new), "unpacked": "linked-gen.sqlite",
                    "license": "CC BY-SA 4.0",
                },
                {
                    "id": "linked-exo", "title": "Exo", "file": "linked-exo.sqlite",
                    "url": "https://example.org/linked-exo.sqlite",
                    "sha256": oa.sha256_file(exo_new), "size": exo_new.stat().st_size,
                    "unpacked_sha256": oa.sha256_file(exo_new), "unpacked": "linked-exo.sqlite",
                    "license": "CC BY-SA 4.0",
                },
            ])

            json1 = tmp / "r1.json"
            md1 = tmp / "r1.md"
            json2 = tmp / "r2.json"
            md2 = tmp / "r2.md"

            rc1 = cr.main([str(old_dir), str(new_dir), "--json-out", str(json1), "--md-out", str(md1), "--seed", "42", "--sample-size", "12"])
            rc2 = cr.main([str(old_dir), str(new_dir), "--json-out", str(json2), "--md-out", str(md2), "--seed", "42", "--sample-size", "12"])

            self.assertEqual(rc1, 2)
            self.assertEqual(rc2, 2)
            self.assertEqual(json1.read_text(encoding="utf-8"), json2.read_text(encoding="utf-8"))
            self.assertEqual(md1.read_text(encoding="utf-8"), md2.read_text(encoding="utf-8"))

            report = json.loads(json1.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "fail")
            flag_codes = {f["code"] for f in report["integrity_flags"]}
            self.assertIn("unexplained-drop", flag_codes)
            self.assertIn("relabeling", flag_codes)
            self.assertIn("license-change", flag_codes)
            self.assertIn("ambiguous-duplicate", flag_codes)

            c = report["counts"]
            self.assertGreater(c["added"], 0)
            self.assertGreater(c["removed"], 0)
            self.assertGreater(c["speaker_changed"], 0)
            self.assertGreater(c["uncertainty_changed"], 0)
            self.assertGreater(c["review_changed"], 0)
            self.assertGreater(c["license_attribution_source_changed"], 0)
            self.assertGreater(c["ambiguous_duplicates"], 0)
            self.assertGreater(c["needs_review"], 0)
            self.assertLessEqual(report["sample"]["sampled_count"], 12)

            # Input files untouched (linked-gen.sqlite was not left in old_dir)
            self.assertFalse((old_dir / "linked-gen.sqlite").exists())

    def test_visibility_hidden_and_doubtful_always_needs_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            old_dir = tmp / "old"
            new_dir = tmp / "new"
            old_dir.mkdir()
            new_dir.mkdir()

            _make_philo_db(
                old_dir / "philo.sqlite",
                works=[(1, "tlg0018.tlg001", "Opif.")],
                sections=[(1, "urn:cts:greekLit:tlg0018.tlg001.1st1K-grc1.1", "Text", 1, "1", "1")],
                citations=[(1, 1001001, "quote", "high")],
                doubtful=[],
            )
            _make_philo_db(
                new_dir / "philo.sqlite",
                works=[(1, "tlg0018.tlg001", "Opif.")],
                sections=[(1, "urn:cts:greekLit:tlg0018.tlg001.1st1K-grc1.1", "Text", 1, "1", "1")],
                citations=[(1, 1001001, "quote", "low")],
                doubtful=[("tlg0018.tlg001.1", "1", "said", "uncertain attribution", "quote")],
            )

            report = cr.build_report(str(old_dir), str(new_dir), reader="philo", verify_checksums=False)
            self.assertEqual(report["status"], "fail")
            flag_codes = {f["code"] for f in report["integrity_flags"]}
            self.assertIn("hidden-record", flag_codes)
            self.assertIn("relabeling", flag_codes)
            self.assertGreater(report["counts"]["added_hidden"], 0)
            self.assertGreaterEqual(report["counts"]["needs_review"], 2)  # doubtful (hidden) + low confidence citation

    def test_english_and_rashi_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            e1, e2 = tmp / "e1", tmp / "e2"
            e1.mkdir()
            e2.mkdir()
            _make_english_db(e1 / "bsb.sqlite", verses=[(1001001, "In the beginning")], maps=[(1001001, 1, "same", "words", "Gen 1:1", 1001001, 0, 16)])
            _make_english_db(e2 / "bsb.sqlite", verses=[(1001001, "In the beginning God")], maps=[(1001001, 1, "same", "words", "Gen 1:1", 1001001, 0, 20)])
            rep_e = cr.build_report(str(e1), str(e2), reader="english", verify_checksums=False)
            self.assertEqual(rep_e["counts"]["text_changed"], 2)  # verse + map end offset
            self.assertEqual(rep_e["status"], "pass")

            r1, r2 = tmp / "r1", tmp / "r2"
            r1.mkdir()
            r2.mkdir()
            _make_rashi_db(r1 / "rashi.sqlite", comments=[(100100101, "", "H", "Body", None, None)])
            _make_rashi_db(r2 / "rashi.sqlite", comments=[(100100101, "", "H", "Body updated", None, None)])
            rep_r = cr.build_report(str(r1), str(r2), reader="rashi", verify_checksums=False)
            self.assertEqual(rep_r["counts"]["text_changed"], 1)
            self.assertEqual(rep_r["status"], "pass")

    def test_checksum_mismatch_and_unsafe_paths_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            d1 = tmp / "d1"
            d2 = tmp / "d2"
            d1.mkdir()
            d2.mkdir()
            _make_rashi_db(d1 / "rashi.sqlite", comments=[])
            _make_rashi_db(d2 / "rashi.sqlite", comments=[])
            _write_manifest(d1, [{
                "id": "rashi", "title": "Rashi", "file": "rashi.sqlite",
                "url": "https://example.org/rashi.sqlite",
                "sha256": "0" * 64, "size": (d1 / "rashi.sqlite").stat().st_size,
                "unpacked_sha256": "0" * 64, "unpacked": "rashi.sqlite", "license": "Public-Domain",
            }])
            with self.assertRaises(cr.CompareError):
                cr.build_report(str(d1), str(d2), reader="rashi", verify_checksums=True)

            # Unsafe zip member
            bad_zip = d2 / "bad.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.writestr("../escape.txt", "oops")
            with self.assertRaises(cr.CompareError):
                cr.check_zip_safety(bad_zip)

            # Unsafe manifest filename
            _write_manifest(d2, [{
                "id": "rashi", "title": "Rashi", "file": "../rashi.sqlite",
                "url": "https://example.org/rashi.sqlite",
                "sha256": "0" * 64, "size": 0,
                "unpacked_sha256": "0" * 64, "unpacked": "rashi.sqlite", "license": "Public-Domain",
            }])
            with self.assertRaises(cr.CompareError):
                cr.build_report(str(d2), str(d2), reader="rashi", verify_checksums=False)

    def test_models_catalog_comparison(self):
        report = cr.build_report("models-v1", "models-v2", seed=123, sample_size=8, root=ROOT)
        self.assertEqual(report["old"]["release"], "models-v1")
        self.assertEqual(report["new"]["release"], "models-v2")
        self.assertEqual(report["counts"]["old_total"], 55)
        self.assertEqual(report["counts"]["new_total"], 281)
        self.assertEqual(report["counts"]["added"], 226)
        self.assertEqual(report["counts"]["removed"], 0)
        self.assertEqual(report["sample"]["sampled_count"], 8)


if __name__ == "__main__":
    unittest.main()
