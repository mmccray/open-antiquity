"""Labels must agree with the license recorded for each source: manifest, release page, catalog and channel."""
import hashlib
import json
import tempfile
import unittest

from support import GOOD, ROOT, apply, copy_good

import build_catalog
import check_licenses
import oalib as oa
import validate_catalog as v

RECORD, SETS, LOCK = "catalog/licenses.json", "catalog/datasets.json", "catalog/releases.json"
DEMO = ("releases", "demo-v1")


def put(file, *way, value):
    return {"file": file, "set": list(way), "value": value}


def problems(*edits):
    """Codes and places after the edits, with the catalog built again."""
    with tempfile.TemporaryDirectory() as tmp:
        root = copy_good(tmp)
        for e in edits:
            e(root) if callable(e) else apply(root, e)
        (root / "catalog/catalog.json").write_text(oa.dump_json(build_catalog.build(root)), encoding="utf-8")
        return {(p.code, p.where) for p in v.validate(root)}


def relabel(root, label):
    """Publish demo-v1 with another label in its manifests, checksums and all."""
    folder = root / "catalog/releases/demo-v1"
    lock = oa.read_json(root / LOCK)
    channel = oa.read_json(root / "channels/demo.json")
    for name in ("manifest.tsv", "manifest.json"):
        data = (folder / name).read_text(encoding="utf-8").replace("CC BY-SA 4.0", label).encode()
        (folder / name).write_bytes(data)
        a = next(a for a in lock["releases"][0]["assets"] if a["name"] == name)
        a.update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
        if name == "manifest.tsv":
            channel.update(manifest_size=a["size"], manifest_sha256=a["sha256"])
    (root / LOCK).write_text(json.dumps(lock), encoding="utf-8")
    (root / "channels/demo.json").write_text(json.dumps(channel), encoding="utf-8")


class Mismatch(unittest.TestCase):
    def test_matching_labels_pass(self):
        self.assertEqual(problems(), set())
        self.assertEqual(v.validate(GOOD), [])

    def test_manifest(self):
        found = problems(lambda root: relabel(root, "CC BY 4.0"), put(SETS, "datasets", 0, "licenses", value=["CC-BY-SA-4.0"]))
        self.assertEqual(found, {("license-mismatch", "demo-v1/demo.sqlite.xz")})

    def test_catalog(self):
        self.assertIn(("license-mismatch", "models-v1"), problems(put(SETS, "datasets", 1, "licenses", value=["CC0-1.0"])))

    def test_channel(self):
        where = ("license-mismatch", "channels/demo.json")
        self.assertEqual(problems(put("channels/demo.json", "licenses", value=["CC-BY-4.0"])), {where})
        self.assertEqual(problems({"file": "channels/demo.json", "delete": ["licenses"]}), {where})

    def test_source(self):
        found = problems(put(SETS, "datasets", 1, "sources", 0, "license", value="CC0-1.0"))
        self.assertEqual(found, {("license-mismatch", "models-v1, source m")})

    def test_model_made_from_another_work(self):
        self.assertIn(("license-mismatch", "models-v1/jar.usdz"),
                      problems(put(RECORD, "works", "https://example.org/jar", "license", value="CC-BY-SA-4.0")))
        self.assertIn(("credit-missing", "models-v1/jar.usdz"),
                      problems(put(RECORD, "works", "https://example.org/jar", "by", value="Another Maker")))
        self.assertIn(("license-unrecorded", "models-v1/jar.usdz"),
                      problems({"file": RECORD, "delete": ["works", "https://example.org/jar"]}))


class Credit(unittest.TestCase):
    def test_credit_left_out(self):
        found = problems(put(RECORD, "sources", "s", "credit", value=["Example Maker", "Second Maker"]))
        self.assertEqual(found, {("credit-missing", "demo-v1, source s")})

    def test_source_left_out_of_an_excluded_release(self):
        self.assertEqual(problems(put(SETS, "excluded", 0, "sources", value=[])), {("credit-missing", "tiles-v1")})

    def test_release_page_must_say_the_license(self):
        found = problems(put(LOCK, "releases", 2, "description", value="© Example Mappers. CC BY 4.0."))
        self.assertEqual(found, {("license-uncorrected", "tiles-v1")})


class Correction(unittest.TestCase):
    """A published label that is wrong stays, and is corrected beside it."""

    WRONG = (lambda root: relabel(root, "CC BY 4.0"), put(SETS, "datasets", 0, "licenses", value=["CC-BY-SA-4.0"]),
             put(RECORD, *DEMO, "embedded_label", value="CC BY 4.0"),
             put(RECORD, *DEMO, "correction", value=["License correction: CC BY-SA 4.0"]))
    NOTE = put(SETS, "datasets", 0, "license_note", value="The manifest says CC BY 4.0; CC BY-SA 4.0 is right.")
    PAGE = put(LOCK, "releases", 0, "description", value="License correction: CC BY-SA 4.0.")

    def test_corrected_in_both_places(self):
        self.assertEqual(problems(*self.WRONG, self.NOTE, self.PAGE), set())

    def test_corrected_in_one_place(self):
        for one in (self.NOTE, self.PAGE):
            self.assertEqual(problems(*self.WRONG, one), {("license-uncorrected", "demo-v1")})


class Unclear(unittest.TestCase):
    DOUBT = put(RECORD, "sources", "s", "status", value="unclear")

    def test_no_new_release_may_have_it(self):
        self.assertEqual(problems(self.DOUBT), {("license-unclear", "demo-v1"), ("license-unclear", "channels/demo.json")})

    def test_an_old_one_must_say_so_everywhere(self):
        manifest = next(a["sha256"] for a in oa.read_json(GOOD / LOCK)["releases"][0]["assets"] if a["name"] == "manifest.tsv")
        legacy = ("demo-v1", "manifest.tsv", manifest)
        said = [self.DOUBT, {"file": "REVIEW.md", "text": ["`demo-v1`, `channels/demo.json`\n"]}]
        for file, way in ((SETS, ("datasets", 0)), ("channels/demo.json", ())):
            said += [put(file, *way, "license_status", value="unclear"), put(file, *way, "license_note", value="In doubt.")]
        self.assertIn(("license-unclear", "demo-v1"), problems(*said))
        check_licenses.LEGACY_UNCLEAR.add(legacy)
        self.addCleanup(check_licenses.LEGACY_UNCLEAR.discard, legacy)
        self.assertEqual(problems(*said), set())
        for i in range(1, len(said)):
            self.assertIn("license-unclear", {code for code, _ in problems(*said[:i], *said[i + 1:])}, said[i])


class Exceptions(unittest.TestCase):
    def test_a_new_file_cannot_use_the_exception(self):
        """The same tag with another file, and another tag with the same license, are both refused."""
        self.assertIn(("license-restricted", "tiles-v1"), problems(put(LOCK, "releases", 2, "assets", 4, "sha256", value="0" * 64)))
        self.assertIn(("license-restricted", "demo-v1"), problems(put(RECORD, *DEMO, "files", "*", value=["ODbL-1.0"])))

    def test_no_channel_may_point_at_it(self):
        def move(root):
            c = oa.read_json(root / "channels/demo.json")
            m = next(a for a in oa.read_json(root / LOCK)["releases"][2]["assets"] if a["name"] == "manifest.tsv")
            c.update(base_url=oa.RELEASE_PREFIX + "tiles-v1", manifest_size=m["size"], manifest_sha256=m["sha256"], licenses=["ODbL-1.0"])
            (root / "channels/demo.json").write_text(json.dumps(c), encoding="utf-8")
        self.assertIn(("license-restricted", "channels/demo.json"), problems(move))

    def test_unrecorded_release_or_source(self):
        self.assertIn(("license-unrecorded", "demo-v1"), problems({"file": RECORD, "delete": list(DEMO)}))
        self.assertIn(("license-unrecorded", "demo-v1, source s"), problems({"file": RECORD, "delete": ["sources", "s"]}))
        self.assertIn(("license-unrecorded", "demo-v1, source s"), problems(put(RECORD, "sources", "s", "evidence", value="")))


class Repository(unittest.TestCase):
    """The published data itself."""

    def setUp(self):
        self.record = oa.read_json(ROOT / RECORD)
        self.lock = {r["tag"]: r for r in oa.read_json(ROOT / LOCK)["releases"]}
        self.catalog = oa.read_json(ROOT / "catalog/catalog.json")

    def test_the_exceptions_are_these_and_no_more(self):
        self.assertEqual({k[0]: x for k, x in check_licenses.LEGACY_RESTRICTED.items() if k[0] != "tiles-v1"},
                         {"atlas-levant-v1": {"ODbL-1.0", "LicenseRef-Copernicus-DEM"}})
        self.assertEqual({k[0] for k in check_licenses.LEGACY_UNCLEAR}, {"linked-v1", "linked-v2", "hebrew-dictionary-septuagint-v1"})

    def test_first_map_is_odbl_and_credits_openstreetmap(self):
        entry = next(e for e in self.catalog["excluded"] if e["release"] == "atlas-levant-v1")
        self.assertEqual(entry["licenses"], ["ODbL-1.0"])
        for text in (entry["attribution"], self.lock["atlas-levant-v1"]["description"]):
            self.assertIn("© OpenStreetMap contributors", text)

    def test_who_is_he_is_share_alike(self):
        entry = next(d for d in self.catalog["datasets"] if d["id"] == "who-is-he-v1")
        self.assertEqual((entry["licenses"], entry["published_license"]), (["CC-BY-SA-4.0"], "CC BY 4.0"))
        self.assertEqual(oa.read_json(ROOT / "channels/referents.json")["licenses"], ["CC-BY-SA-4.0"])

    def test_septuagint_layer_is_not_called_clear(self):
        self.assertEqual(self.record["sources"]["lxx-morph"]["status"], "unclear")
        self.assertEqual({d["release"] for d in self.catalog["datasets"] if d.get("license_status")}, {"linked-v1", "linked-v2", "hebrew-dictionary-septuagint-v1"})
        self.assertEqual(oa.read_json(ROOT / "channels/linked.json")["license_status"], "unclear")

    def test_testflight_only_texts_are_nowhere(self):
        for tag, r in self.lock.items():
            for a in r["assets"]:
                self.assertNotRegex(a["name"].lower(), r"delitzsch|lexicon|lxx|tbesh", tag)
        for folder in ("channels", "catalog"):
            for path in (ROOT / folder).rglob("*"):
                if path.is_file():
                    self.assertNotRegex(path.read_text(encoding="utf-8").lower(), r"nt-delitzsch|online ?bible|streams in the negev", path.name)


if __name__ == "__main__":
    unittest.main()
