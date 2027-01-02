import copy
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from support import GOOD, ROOT

import build_catalog as b
import oalib as oa


class Build(unittest.TestCase):
    def test_catalog_is_reproducible(self):
        for root in (GOOD, ROOT):
            text = (root / "catalog/catalog.json").read_text(encoding="utf-8")
            self.assertTrue(oa.dump_json(b.build(root)) == text, "%s is out of date" % root)

    def test_every_release_and_channel_is_covered(self):
        catalog = oa.read_json(ROOT / "catalog/catalog.json")
        tags = {d["release"] for d in catalog["datasets"]} | {e["release"] for e in catalog["excluded"]}
        self.assertEqual(tags, {r["tag"] for r in oa.read_json(ROOT / "catalog/releases.json")["releases"]})
        channels = {p.stem for p in (ROOT / "channels").glob("*.json")}
        self.assertEqual({d["channel"] for d in catalog["datasets"]} - {None}, channels)

    def test_ai_links_are_declared(self):
        for d in oa.read_json(ROOT / "catalog/catalog.json")["datasets"]:
            self.assertEqual("ai" in d["links"]["made_by"], d["id"].startswith(("linked-hebrew", "parallels", "kjv", "hebrew-dictionary-v1", "peshitta-v1")), d["id"])


class Facts(unittest.TestCase):
    def test_link_methods_and_coverage_of_a_word_study(self):
        with closing(sqlite3.connect(":memory:")) as c:
            c.executescript("""
                create table meta (key, value);
                create table made (id, method);
                insert into made values (1, 'ai-generated'), (2, 'automatic');
                create table word (verse);
                insert into word values (18001001), (18001001), (18001002);
                create table source (id, title, author, license, url, version, credit, changes);
                insert into source values ('s', 'T', 'A', 'CC BY-SA 4.0', 'https://example.org', '1', 'C', 'None.');
                create table renders (made); insert into renders values (1), (1), (2);
                create table fits (made); create table comments (made); create table cites (made);
                create table tagged (made); create table leads (made); insert into leads values (2);""")
            f = b.database_facts(c)
        self.assertEqual((f["books"], f["verses"], f["links"]), (1, 2, {"automatic": 2, "ai": 2}))
        self.assertEqual(f["source_rows"][0]["license"], "CC-BY-SA-4.0")

    def test_link_methods_of_parallels_and_of_philo(self):
        with closing(sqlite3.connect(":memory:")) as c:
            c.executescript("""
                create table meta (key, value);
                create table made (id, method);
                insert into made values (1, 'ai-generated'), (2, 'automatic'), (3, '');
                create table pair (made); insert into pair values (1), (2);
                create table aligned (made); insert into aligned values (2), (2), (3);""")
            self.assertEqual(b.database_facts(c), {"links": {"automatic": 3, "ai": 1, "unstated": 1}})
        with closing(sqlite3.connect(":memory:")) as c:
            c.executescript("""
                create table meta (key, value); insert into meta values ('id', 'philo');
                create table citation (kind); insert into citation values ('source'), ('source'), ('inferred');""")
            self.assertEqual(b.database_facts(c), {"links": {"published": 2, "automatic": 1}})

    def test_same_source_in_two_files(self):
        kept, row = {}, {"id": "s", "license": "CC0-1.0", "changes": "None."}
        b.merge_source("t", kept, row)
        b.merge_source("t", kept, dict(row, changes="Cut."))
        b.merge_source("t", kept, row)
        self.assertEqual(kept["s"]["changes"], "None. | Cut.")
        with self.assertRaises(ValueError):
            b.merge_source("t", kept, dict(row, license="CC-BY-4.0"))


class Lock(unittest.TestCase):
    def setUp(self):
        self.raw = [{"tag_name": "demo-v1", "draft": False, "published_at": "2026-01-01T00:00:00Z",
                     "assets": [{"name": "a", "size": 1, "digest": "sha256:" + "a" * 64}]},
                    {"tag_name": "next-v1", "draft": True, "published_at": None, "assets": []}]

    def test_published_files_may_not_change(self):
        lock = b.lock_releases(self.raw, [])
        self.assertEqual([r["tag"] for r in lock], ["demo-v1"])
        self.assertEqual(b.lock_releases(self.raw, lock), lock)
        self.assertEqual((lock[0]["title"], lock[0]["description"]), ("", ""))
        said = b.lock_releases([dict(self.raw[0], name="Demo", body="CC BY 4.0\r\n")], lock)[0]
        self.assertEqual((said["title"], said["description"]), ("Demo", "CC BY 4.0\n"))
        changed = copy.deepcopy(self.raw)
        changed[0]["assets"][0]["digest"] = "sha256:" + "b" * 64
        for raw in (changed, []):
            with self.assertRaises(ValueError):
                b.lock_releases(raw, lock)

    def test_fetch_checks_what_it_downloads(self):
        good = {a["name"]: a for a in oa.read_json(GOOD / "catalog/releases.json")["releases"][0]["assets"]}
        folder = GOOD / "catalog/releases/demo-v1"
        raw = [{"tag_name": "demo-v1", "draft": False, "published_at": "2026-01-01T00:00:00Z",
                "assets": [{"name": n, "size": good[n]["size"], "digest": "sha256:" + good[n]["sha256"]} for n in good]}]

        def opener(url, timeout=None, spoil=b""):
            if url.startswith("https://api.github.com/"):
                return io.BytesIO(json.dumps(raw).encode())
            return io.BytesIO((folder / url.rsplit("/", 1)[-1]).read_bytes()[len(spoil):] + spoil)

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "catalog").mkdir()
            b.fetch(tmp, opener)
            self.assertEqual((Path(tmp) / "catalog/releases/demo-v1/manifest.tsv").read_bytes(), (folder / "manifest.tsv").read_bytes())
            with self.assertRaises(ValueError):
                b.fetch(tmp, lambda url, timeout=None: opener(url, spoil=b"?"))


if __name__ == "__main__":
    unittest.main()
