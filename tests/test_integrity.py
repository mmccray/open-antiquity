"""The data integrity gate (integrity/): each way to lose, hide, relabel or soften data fails, on a small repository made up
here. Standard library only; no network."""
import contextlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integrity"))
import check  # noqa: E402
import derive  # noqa: E402
import gate  # noqa: E402
import readers  # noqa: E402

ROWS = [("isa.1", "Jesus", 1, "Come near to me"), ("isa.2", "the LORD", 1, "Before Abraham was"), ("gen.1", "Moses", 1, "In the beginning"),
        ("gen.2", "Moses", 1, "And the earth"), ("gen.3", "Moses", 0, "A licensed text")]
ENTRY = {"id": "held", "channel": "toy", "packs": ["toy"], "effect": "hide", "category": "licence-hold", "where": "one text", "records": 1,
         "reason": "The licence of this text does not allow it here.", "date": "2026-12-31", "document": "README.md"}


@readers.reader("toy")
def toy(t):
    for r in t("SELECT * FROM row"):
        yield "row", r["id"], {"speaker": r["speaker"]}, bool(r["shown"]), {"text": gate.exact(r["text"])}


class Toy(unittest.TestCase):
    """A repository with one pack, whose source shows all five rows and whose allowlist hides one."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("integrity/expected", "integrity/built", "data/toy", "out"):
            (self.root / name).mkdir(parents=True)
        (self.root / "README.md").write_text("One text is held.\n")
        (self.root / "pins.json").write_text("{}\n")
        self.save("registry.json", {"channels": {"toy": {"manifest": "data/toy/manifest.tsv", "reader": "toy", "folder": "data/toy", "sources": ["pins.json"]}},
                                    "files": {}, "watched": ["data"], "not-packs": []})
        self.save("allowlist.json", [ENTRY])
        self.pack(ROWS)
        e = derive.Expected()
        for ident, speaker, shown, text in ROWS:
            record = ("row", ident, {"speaker": speaker}, True, {"text": text})
            e.add(*record) if shown else e.change("held", record, (*record[:3], False, record[4]))
        pins = {"pins.json": gate.sha256((self.root / "pins.json").read_bytes())}
        self.expect(derive.written("toy", "toy", e, pins))
        self.record()

    def save(self, name, value):
        (self.root / "integrity" / name).write_text(json.dumps(value))

    def expect(self, value):
        digest = gate.write(self.root / "integrity/expected/toy.json", value)
        derive.lock(self.root / "integrity/expectations.tsv", "toy", digest, "2026-12-31", "First expectations of the toy")

    def pack(self, rows):
        path = self.root / "data/toy/toy.sqlite.xz"
        plain = self.root / "out/toy.sqlite"
        plain.unlink(missing_ok=True)
        with contextlib.closing(sqlite3.connect(plain)) as con:
            con.execute("CREATE TABLE row (id TEXT, speaker TEXT, shown INTEGER, text TEXT)")
            con.executemany("INSERT INTO row VALUES (?,?,?,?)", rows)
            con.commit()
        path.write_bytes(__import__("lzma").compress(plain.read_bytes()))
        (self.root / "data/toy/manifest.tsv").write_text(f"id\tfile\tunpacked_sha256\ntoy\ttoy.sqlite.xz\t{gate.sha256(plain.read_bytes())}\n")

    def record(self):
        """The built manifest, as an agent would remake it to go with a changed pack."""
        plain = self.root / "out/toy.sqlite"
        gate.write(self.root / "integrity/built/toy.json", {"pack": "toy", "sha256": gate.sha256(plain.read_bytes()),
                   "streams": gate.finished(gate.summary(readers.records("toy", plain)))})

    def problems(self):
        g = check.Gate(self.root)
        out = g.unregistered() + g.locked() + g.allowed()
        for pack, p in g.packs().items():
            out += g.committed(pack, p)
            if where := g.artifact(pack, p):
                out += g.artifact_problems(pack, p, where)
        return out

    def broken(self, words):
        found = self.problems()
        self.assertTrue(any(words in x for x in found), f"{words!r} is not in {found}")

    def changed(self, rows, words):
        """Fails whether or not the built manifest is remade to match."""
        self.pack(rows)
        self.broken("is not")
        self.record()
        self.broken(words)

    def test_a_sound_repository_passes(self):
        self.assertEqual(self.problems(), [])
        self.assertEqual(check.Gate(self.root).problems(read=False), [])

    def test_a_dropped_row_fails(self):
        self.changed(ROWS[1:], "4 records, and its sources give 5: some were dropped")

    def test_a_row_put_in_the_place_of_a_dropped_one_fails(self):
        self.changed([("isa.9", *ROWS[0][1:]), *ROWS[1:]], "as many records as its sources give, but not the same ones")

    def test_a_hidden_row_fails(self):
        self.changed([(*ROWS[0][:2], 0, ROWS[0][3]), *ROWS[1:]], "2 records are hidden, and its sources give 1")

    def test_a_hidden_row_in_exchange_for_a_held_one_fails(self):
        self.changed([(*ROWS[0][:2], 0, ROWS[0][3]), *ROWS[1:4], (*ROWS[4][:2], 1, ROWS[4][3])], "records have exchanged")

    def test_a_changed_label_fails(self):
        self.changed([("isa.1", "the Servant", 1, ROWS[0][3]), *ROWS[1:]], "speaker = 'Jesus' on 0 records, and its sources give 1")

    def test_two_rows_that_exchange_labels_fail(self):
        a, b = ROWS[:2]
        self.changed([(a[0], b[1], 1, a[3]), (b[0], a[1], 1, b[3]), *ROWS[2:]], "records have exchanged")

    def test_a_softened_text_fails(self):
        self.changed([(*ROWS[0][:3], "Come near, perhaps"), *ROWS[1:]], "the words of its text are not those of its sources")

    def test_an_omitted_manifest_fails(self):
        for kind in ("expected", "built"):
            path = self.root / f"integrity/{kind}/toy.json"
            kept = path.read_bytes()
            path.unlink()
            self.broken(f"no integrity/{kind}/toy.json")
            path.write_bytes(kept)

    def test_a_known_fault_is_of_one_release_and_is_said_each_time(self):
        self.pack(ROWS[1:])
        (self.root / "data/toy/toy.sqlite.xz").unlink()       # a published release, which the repository only names
        registry = json.loads((self.root / "integrity/registry.json").read_text())
        manifest = (self.root / "data/toy/manifest.tsv").read_bytes()
        known = {"manifest_sha256": gate.sha256(manifest), "date": "2026-12-31", "reason": "One row was lost; the correction waits."}
        for change, passes in (({}, True), ({"reason": ""}, False), ({"date": ""}, False), ({"manifest_sha256": "0"}, False)):
            registry["channels"]["toy"]["faulty"] = {**known, **change}
            self.save("registry.json", registry)
            g = check.Gate(self.root)
            self.assertEqual(g.problems(read=False) == [], passes, change)
            self.assertEqual(len(g.notices), int(passes))

    def test_a_missing_pack_fails(self):
        (self.root / "data/toy/manifest.tsv").unlink()
        self.broken("registered in integrity/registry.json, and missing")
        (self.root / "data/toy/manifest.tsv").write_text("id\tfile\tunpacked_sha256\n")
        self.assertTrue(any("was one dropped?" in x for x in check.Gate(self.root).problems(read=False)))

    def test_an_unregistered_pack_fails(self):
        (self.root / "data/english").mkdir()
        self.broken("data/english: not registered")
        with (self.root / "data/toy/manifest.tsv").open("a") as f:
            f.write("bsb\tbsb.sqlite.xz\tab\n")
        self.broken("bsb: no integrity/expected/bsb.json")

    def test_expectations_changed_without_a_word_fail(self):
        path = self.root / "integrity/expected/toy.json"
        path.write_text(path.read_text().replace('"n": 5', '"n": 4'))
        self.broken("changed, or new, and expectations.tsv does not say why")

    def test_expectations_changed_for_a_viewpoint_fail(self):
        path = self.root / "integrity/expectations.tsv"
        path.write_text(path.read_text().replace("First expectations of the toy", "Removed the messianic speaker labels"))
        self.broken("data is never changed for its viewpoint")

    def test_new_sources_ask_for_new_expectations(self):
        (self.root / "pins.json").write_text('{"new": 1}\n')
        self.broken("pins.json is not the one its expectations were derived from")

    def test_a_source_that_hides_fails(self):
        value = json.loads((self.root / "integrity/expected/toy.json").read_text())
        value["streams"]["row"]["hidden"] = 1
        self.expect(value)
        self.broken("a source hides nothing")

    def test_an_invalid_allowlist_entry_fails(self):
        for change, words in (
                ({"reason": ""}, "no reason"), ({"reason": None}, "no reason"), ({"reason": "because"}, "no reason"),
                ({"date": ""}, "no date"), ({"date": "31 December"}, "no date"), ({"packs": []}, "names no pack"),
                ({"records": 0}, "how many records"), ({"records": 2}, "is for 2 records"), ({"packs": ["other"]}, "names 1 packs"),
                ({"category": "taste"}, "category must be"), ({"category": "no-place"}, "may hide a record"),
                ({"document": "nothing.md"}, "no document"), ({"effect": "soften"}, "effect must be"), ({"extra": 1}, "is not a field"),
                ({"reason": "The speaker label is a theological claim of the source."}, "never changed, hidden or dropped for its viewpoint"),
                ({"reason": "The attribution reflects one viewpoint and may be disputed."}, "never changed, hidden or dropped for its viewpoint"),
                ({"reason": "Readers may find this Christian interpretation sensitive."}, "never changed, hidden or dropped for its viewpoint"),
                ({"where": "messianic links"}, "never changed, hidden or dropped for its viewpoint")):
            with self.subTest(change):
                self.save("allowlist.json", [{**ENTRY, **change}])
                self.broken(words)

    def test_an_entry_does_only_what_it_says(self):
        for effect, words in (("relabel", "hides records and does not say so"), ("drop", "a drop adds records")):
            self.save("allowlist.json", [{**ENTRY, "effect": effect, "fields": ["row"]}])
            self.broken(words)

    def test_a_missing_entry_and_one_that_is_not_used_fail(self):
        self.save("allowlist.json", [])
        self.broken("allowlist.json has no entry for it")
        self.save("allowlist.json", [ENTRY, {**ENTRY, "id": "more"}])
        self.broken("allowlist more: names 1 packs, and is used in none")

    def test_a_compiler_cannot_end_with_a_changed_pack(self):
        self.pack(ROWS[1:])
        with self.assertRaises(check.Broken) as raised:
            check.verify(self.root / "data/toy", self.root / "integrity/new", self.root)
        self.assertIn("some were dropped", str(raised.exception))
        self.assertFalse((self.root / "integrity/new").exists())
        self.pack(ROWS)
        self.assertEqual(check.verify(self.root / "data/toy", self.root / "integrity/new", self.root), ["toy"])
        self.assertTrue((self.root / "integrity/new/toy.json").is_file())


class Repository(unittest.TestCase):
    def test_every_published_pack_passes(self):
        self.assertEqual(check.Gate().problems(), [])

    def test_both_compilers_ask_the_gate(self):
        for name in ("tools/import_philo.py", "tools/hexapla/compile_hexapla.py"):
            self.assertRegex((ROOT / name).read_text(encoding="utf-8"), r"from check import (compiled|held)", name)

    def test_ci_runs_the_check_and_never_writes_expectations(self):
        text = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / ".github/workflows").glob("*.yml"))
        self.assertIn("python3 integrity/check.py", text)
        self.assertNotRegex(text, r"derive\.py|--write|--record|continue-on-error|\|\| true")


if __name__ == "__main__":
    unittest.main()
