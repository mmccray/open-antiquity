"""The data integrity gate reads a maps pack, a ZIP of JSON tables: nothing in it can be lost, moved or relabeled unseen."""
import copy
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integrity"))
import check  # noqa: E402
import gate  # noqa: E402
import gazetteer  # noqa: E402
import readers  # noqa: E402

CREDIT = {"title": "A source", "url": "https://example.org/", "version": "1", "license": "CC BY 4.0", "attribution": "Its makers", "changes": "None"}
PACK = {
    "pack.json": {"pack": {"id": "toy", "kind": "places", "title": "Places", "license": "CC BY 4.0", "attribution": "Its makers", "changes": "None"}, "sources": {"openbible": CREDIT}},
    "place.json": {"schema": 1, "table": "place", "rows": [
        {"id": "ai-1", "kind": "settlement", "lat": 31.9, "lon": 35.2, "location_certainty": "probable", "source_id": "openbible", "site": "et Tell",
         "external_ids": {"openbible": "a1", "wikidata": ["Q1"], "tipnr": ["Ai@Gen.12.8"]}, "alternatives": [{"name": "Nisya", "lat": 31.8, "lon": 35.3, "source_id": "wikidata"}]}]},
    "place_name.json": {"schema": 1, "table": "place_name", "rows": [
        {"place_id": "ai-1", "language": "hbo", "edition": "wlc", "name": "עַי", "source_id": "macula-hebrew", "source_ref": "Gen.12.8", "is_preferred": True}]},
    "verse_place.json": {"schema": 1, "table": "verse_place", "rows": [
        {"verse": "Gen.12.8", "place_id": "ai-1", "confidence": 1.0, "source_id": "openbible"},
        {"verse": "Gen.12.8", "place_id": "ai-1", "confidence": 1, "source_id": "macula-hebrew", "edition": "wlc", "token_start": 9, "token_end": 9}]},
    "versification.json": {"schema": 1, "table": "versification", "rows": [{"canonical_ref": "Gen.32.1", "edition": "wlc", "edition_ref": "Gen.32.2"}]},
}


class MapsPack(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def streams(self, held):
        path = self.folder / "toy.zip"
        with zipfile.ZipFile(path, "w") as z:
            for name, value in held.items():
                z.writestr(name, json.dumps(value))
        return gate.finished(gate.summary(readers.records("gazetteer", path)))

    def test_every_part_of_a_row_is_held(self):
        sound = self.streams(PACK)
        self.assertEqual(set(sound), {"pack", "credit", "place", "also", "joined", "site", "name", "verse", "word", "numbering"})
        self.assertEqual(gate.differences("toy", sound, self.streams(PACK)), [])
        place, name, links, numbers = (PACK[n]["rows"] for n in ("place.json", "place_name.json", "verse_place.json", "versification.json"))
        for file, n, row in (("place.json", 0, place[0]), ("place_name.json", 0, name[0]), ("verse_place.json", 0, links[0]), ("verse_place.json", 1, links[1]), ("versification.json", 0, numbers[0])):
            for key, value in row.items():
                changed = copy.deepcopy(PACK)
                other = {bool: lambda: not value, int: lambda: value + 1, float: lambda: value - .2, str: lambda: f"{value}x", list: lambda: [], dict: lambda: {"openbible": "a2"}}[type(value)]()
                changed[file]["rows"][n][key] = other
                self.assertTrue(gate.differences("toy", sound, self.streams(changed)), (file, key))
            lost = copy.deepcopy(PACK)
            del lost[file]["rows"][n]
            self.assertTrue(gate.differences("toy", sound, self.streams(lost)), file)

    def test_a_licence_or_a_credit_that_changes_is_told(self):
        sound = self.streams(PACK)
        for key in CREDIT:
            changed = copy.deepcopy(PACK)
            changed["pack.json"]["sources"]["openbible"][key] = "another"
            self.assertTrue(gate.differences("toy", sound, self.streams(changed)), key)
        self.assertTrue(list(gazetteer.credited([("credit", "x", {"license": "ODbL 1.0"}, True, {"title": "x"})])))

    def test_the_release_is_registered_pack_by_pack(self):
        g = check.Gate()
        packs = {name: p for name, p in g.packs().items() if p["channel"] == "maps"}
        self.assertEqual({r["id"]: r["sha256"] for r in g.manifest("maps")}, {name: p["sha256"] for name, p in packs.items()})
        self.assertEqual(len(packs), 5)
        for name in packs:
            self.assertEqual(g.committed(name, packs[name]), [])

    def test_only_a_zip_that_says_what_it_is_made_from_is_a_pack(self):
        for name, held in (("places.zip", "pack.json"), ("levant.zip", "build.json")):
            with zipfile.ZipFile(self.folder / name, "w") as z:
                z.writestr(held, "{}")
        self.assertEqual(list(check.pack_files(self.folder)), ["places"])

    def test_a_maps_zip_and_a_jsonl_pack_are_both_named(self):
        with zipfile.ZipFile(self.folder / "places.zip", "w") as z:
            z.writestr("pack.json", "{}")
        (self.folder / "peshitta-nt.jsonl.gz").write_bytes(b"")
        (self.folder / "notes.jsonl").write_text("{}\n")
        found = check.pack_files(self.folder)
        self.assertEqual(sorted(found), ["notes", "peshitta-nt", "places"])
        self.assertEqual(check.named_by("peshitta-nt.jsonl.gz"), "peshitta-nt")
        self.assertEqual(check.named_by("places.zip"), "places")
        self.assertEqual(check.named_by("linked-1ch.sqlite.xz"), "linked-1ch")


if __name__ == "__main__":
    unittest.main()
