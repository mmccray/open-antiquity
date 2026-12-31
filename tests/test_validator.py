import json
import tempfile
import unittest
from pathlib import Path

from support import GOOD, HERE, PACK, ROOT, apply, copy_good

import build_catalog
import oalib as oa
import validate_catalog as v

CASES = json.loads((HERE / "fixtures/bad/cases.json").read_text(encoding="utf-8"))


class Fixtures(unittest.TestCase):
    def test_good_fixture_passes(self):
        self.assertEqual(v.validate(GOOD), [])

    def test_each_bad_fixture_fails_for_its_own_reason(self):
        for name, case in CASES.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                root = copy_good(tmp)
                for edit in case["edits"]:
                    apply(root, edit)
                if case["rebuild"]:
                    (root / "catalog/catalog.json").write_text(oa.dump_json(build_catalog.build(root)), encoding="utf-8")
                codes = {p.code for p in v.validate(root)}
                if "catalog-stale" not in case["expect"] and not case["rebuild"]:
                    codes.discard("catalog-stale")  # an edited catalog.json is always stale too
                self.assertEqual(sorted(codes), case["expect"])

    def test_same_answer_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_good(tmp)
            for name in ("license-unknown", "private-key", "checksum-channel"):
                for edit in CASES[name]["edits"]:
                    apply(root, edit)
            self.assertEqual(v.validate(root), v.validate(root))

    def test_one_byte_under_50_mb_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_good(tmp)
            apply(root, {"file": "docs/large.md", "size": oa.MAX_FILE_SIZE - 1})
            self.assertEqual(v.validate(root), [])

    def test_link_out_of_the_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_good(tmp)
            (root / "docs").mkdir()
            (root / "docs/x.md").symlink_to(Path(tmp) / "elsewhere")
            self.assertEqual([p.code for p in v.validate(root)], ["private-path"])

    def test_job_file_is_a_warning_and_strict_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_good(tmp)
            apply(root, {"file": "PROGRESS.md", "text": ["notes\n"]})
            self.assertEqual([p.code for p in v.validate(root)], ["job-file"])
            self.assertEqual(v.main([str(root)]), 0)
            self.assertEqual(v.main([str(root), "--strict"]), 1)

    def test_downloaded_packs(self):
        with tempfile.TemporaryDirectory() as tmp:
            pack = Path(tmp) / "demo-v1/demo.sqlite.xz"
            pack.parent.mkdir()
            pack.write_bytes(PACK)
            self.assertEqual(v.validate(GOOD, tmp), [])
            pack.write_bytes(PACK[:-1] + b"?")
            self.assertEqual([p.code for p in v.validate(GOOD, tmp)], ["checksum-mismatch"])
            pack.write_bytes(PACK + b"?")
            self.assertEqual([p.code for p in v.validate(GOOD, tmp)], ["size-mismatch"])


class Licenses(unittest.TestCase):
    def test_labels_the_releases_use(self):
        self.assertEqual(oa.license_ids("Public domain; tags CC BY 4.0"), ["Public-Domain", "CC-BY-4.0"])
        self.assertEqual(oa.license_ids("Public domain; CC0 1.0"), ["Public-Domain", "CC0-1.0"])
        self.assertEqual(oa.license_ids("CC BY-SA 4.0"), ["CC-BY-SA-4.0"])

    def test_restricted_and_unknown(self):
        for name in ("CC BY-NC 4.0", "CC-BY-NC-SA-4.0", "CC BY-ND 4.0", "ODbL 1.0", "GPL-3.0", "All rights reserved"):
            self.assertEqual(oa.license_problem(oa.license_id(name)), "restricted", name)
        for name in ("", None, "Free", "CC BY", "CC BY 9.0", "CC-BY-4.0 or so"):
            self.assertEqual(oa.license_problem(oa.license_id(name)), "unknown", name)


class Repository(unittest.TestCase):
    """The real repository. These also guard the published files and channels."""

    def test_repository_is_valid(self):
        self.assertEqual([p for p in v.validate(ROOT) if p.code not in v.WARNINGS], [])

    def test_readme_names_every_release(self):  # new-testament-v1 was left out
        found = []
        lock = {r["tag"]: r for r in oa.read_json(ROOT / "catalog/releases.json")["releases"]}
        v.check_readme(ROOT, lock, lambda *a: found.append(a))
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
