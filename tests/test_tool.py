import contextlib
import io
import json
import lzma
import tempfile
import unittest
import urllib.error
from pathlib import Path

from support import GOOD, PACK, ROOT

import oalib as oa
import open_antiquity

CATALOG = GOOD / "catalog/catalog.json"
RELEASES = GOOD / "catalog/releases"


class Tool(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name)
        self.asked = []
        self.answers = {oa.RELEASE_PREFIX + "demo-v1/demo.sqlite.xz": PACK}
        for tag in ("demo-v1", "models-v1"):
            for n in oa.NOTICES:
                self.answers["%s%s/%s" % (oa.RELEASE_PREFIX, tag, n)] = (RELEASES / tag / n).read_bytes()
        self.answers[oa.RELEASE_PREFIX + "models-v1/jar.usdz"] = b"demo model\n"

    def opener(self, url, timeout=None):
        self.asked.append(url)
        answer = self.answers[url]
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)

    def run_tool(self, *args, catalog=CATALOG):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = open_antiquity.main(["--catalog", str(catalog)] + list(args), opener=self.opener)
        return code, out.getvalue(), err.getvalue()

    def download(self, *args):
        return self.run_tool("download", "demo-v1", "--dest", str(self.dest), *args)

    def names(self):
        return sorted(p.name for p in (self.dest / "demo-v1").iterdir())

    def test_list(self):
        code, out, _ = self.run_tool("list")
        self.assertEqual(code, 0)
        self.assertEqual([line.split()[0] for line in out.splitlines()], ["demo-v1", "models-v1"])
        self.assertEqual(len(self.run_tool("list", "--category", "text")[1].splitlines()), 1)
        self.assertEqual(self.asked, [])

    def test_show(self):
        code, out, _ = self.run_tool("show", "demo-v1")
        self.assertEqual(code, 0)
        self.assertIn("automatic (2), ai (1)", out)
        self.assertIn("CC-BY-SA-4.0", out)

    def test_real_catalog_can_be_shown(self):
        path = ROOT / "catalog/catalog.json"
        for d in oa.read_json(path)["datasets"]:
            self.assertEqual(self.run_tool("show", d["id"], catalog=path)[0], 0, d["id"])

    def test_download_unpack_and_verify(self):
        code, out, err = self.download("--unpack")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.names(), ["ATTRIBUTION.md", "LICENSES.txt", "demo.sqlite", "demo.sqlite.xz"])
        self.assertEqual((self.dest / "demo-v1/demo.sqlite").read_bytes(), b"demo pack\n")
        self.assertEqual(self.run_tool("verify", "demo-v1", "--dest", str(self.dest))[0], 0)
        self.asked.clear()
        self.assertEqual(self.download("--unpack")[0], 0)
        self.assertEqual(self.asked, [], "files already here must not be downloaded again")

    def test_one_file(self):
        self.assertEqual(self.run_tool("download", "models-v1", "--file", "jar.usdz", "--dest", str(self.dest))[0], 0)
        self.assertTrue((self.dest / "models-v1/jar.usdz").exists())
        self.assertEqual(self.run_tool("download", "models-v1", "--file", "cup.usdz")[0], 1)

    def test_bad_downloads_are_not_kept(self):
        url = oa.RELEASE_PREFIX + "demo-v1/demo.sqlite.xz"
        for answer, message in ((PACK[:-1] + b"?", "checksum mismatch"), (PACK[:-1], "wrong size"),
                                (PACK + b"?" * 10 ** 6, "wrong size"), (urllib.error.URLError("no route"), "no route")):
            self.answers[url] = answer
            code, _, err = self.download()
            self.assertEqual(code, 1)
            self.assertIn(message, err)
            self.assertEqual(self.names(), ["ATTRIBUTION.md", "LICENSES.txt"])

    def test_own_file_is_replaced_only_with_force(self):
        self.download()
        path = self.dest / "demo-v1/demo.sqlite.xz"
        path.write_bytes(b"mine")
        self.assertEqual(self.run_tool("verify", "demo-v1", "--dest", str(self.dest))[0], 1)
        self.assertEqual(self.download()[0], 1)
        self.assertEqual(path.read_bytes(), b"mine")
        self.assertEqual(self.download("--force")[0], 0)
        self.assertEqual(path.read_bytes(), PACK)

    def test_unknown_and_excluded(self):
        self.assertIn("no dataset", self.run_tool("show", "nothing-v1")[2])
        self.assertIn("ODbL", self.run_tool("download", "tiles-v1", "--dest", str(self.dest))[2])
        self.assertEqual(self.asked, [])

    def test_unsafe_catalog_is_refused(self):
        for key, value in (("name", "../../escape"), ("url", "https://example.org/demo.sqlite.xz")):
            catalog = oa.read_json(CATALOG)
            catalog["datasets"][0]["files"][0][key] = value
            path = self.dest / "catalog.json"
            path.write_text(json.dumps(catalog), encoding="utf-8")
            code, _, err = self.run_tool("download", "demo-v1", "--dest", str(self.dest), catalog=path)
            self.assertEqual(code, 1)
            self.assertIn("unsafe", err)
        self.assertEqual(self.asked, [])

    def test_unpacked_checksum(self):
        path = self.dest / "x.xz"
        path.write_bytes(lzma.compress(b"other data"))
        f = {"name": "x.xz", "unpacked_size": 10, "unpacked_sha256": "0" * 64}
        with self.assertRaisesRegex(open_antiquity.Failure, "after unpacking"):
            open_antiquity.unpack(f, self.dest)
        self.assertFalse((self.dest / "x").exists())


if __name__ == "__main__":
    unittest.main()
