#!/usr/bin/env python3
"""Check this repository and its catalog. Fast, no network, and the same answer every time.

  python3 tools/validate_catalog.py            check the repository
  python3 tools/validate_catalog.py --strict   treat warnings as errors, as CI does
  python3 tools/validate_catalog.py --packs D  also check downloaded packs, one folder a release

docs/CATALOG.md explains every problem code.
"""
import argparse
import collections
import csv
import io
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_catalog  # noqa: E402
import check_licenses  # noqa: E402
import oalib as oa  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
Problem = collections.namedtuple("Problem", "code where message")
WARNINGS = {"job-file"}

# Every file in this repository must match one of these. Anything else could be private.
ALLOWED_PATHS = [re.compile(p) for p in (
    r"(README|ATTRIBUTION|AGENTS|CLAUDE|REVIEW|CONTRIBUTING)\.md",
    r"LICENSES\.txt|manifest\.(json|tsv)|\.gitignore",
    r"channels/[a-z0-9-]+\.json",
    r"catalog/(catalog|datasets|facts|licenses|releases)\.json",
    r"catalog/releases/[a-z0-9-]+/(ATTRIBUTION\.md|LICENSES\.txt|manifest\.(json|tsv))",
    r"docs/[A-Za-z0-9_-]+\.md",
    r"tools/(build_catalog|check_licenses|compare_releases|oalib|open_antiquity|validate_catalog)\.py",
    r"tools/hexapla/[a-z_]+\.(py|json|tsv)|tools/hexapla/release/(ATTRIBUTION\.md|LICENSES\.txt)",
    r"tools/english/[a-z_-]+\.(py|json|tsv)|tools/english/release/(bsb|kjv)/(ATTRIBUTION\.md|LICENSES\.txt)",
    r"tools/hebrew-dictionary/[a-z_]+\.(py|json)|tools/hebrew-dictionary/release/[a-z-]+/(ATTRIBUTION\.md|LICENSES\.txt)",
    r"tools/peshitta/[a-z_]+\.(py|json)",
    r"tools/(import_philo|philo_quotes|scripture_refs|tei_flow)\.py",
    r"integrity/(README\.md|[a-z_]+\.py|(registry|allowlist)\.json|expectations\.tsv|(expected|built)/[a-z0-9-]+\.json)",
    r"sources/[a-z0-9-]+\.json",  # pinned source files: address, commit and checksums, never their contents
    r"tests/test_[a-z_]+\.py|tests/support\.py",
    r"tests/fixtures/.+\.(json|tsv|md|txt)",
    r"tests/fixtures/philo/.+\.xml",  # short made-up TEI files
    r"\.github/workflows/[a-z-]+\.yml",
    r"\.github/ISSUE_TEMPLATE/(data-error|new-dataset)\.yml|\.github/pull_request_template\.md",
)]
JOB_FILES = {"PROGRESS.md"}
PACK_NAMES = re.compile(r"\.(usdz|sqlite\.xz|zip|jsonl\.gz)$")
PRIVATE_CONTENT = [(label, re.compile(p, re.M)) for label, p in (
    ("private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("access token", r"\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}|\bsk-[a-z]+-[A-Za-z0-9_-]{20,}"
                     r"|\bAKIA[0-9A-Z]{16}\b|\bxox[abps]-[A-Za-z0-9-]{10,}"),
    ("path on a private computer", r"/(?:Users|home)/[A-Za-z0-9._-]+/|\b[A-Z]:\\Users\\"),
    ("personal e-mail address", r"[A-Za-z0-9._%+-]+@(?:gmail|icloud|me|outlook|hotmail|yahoo)\.com\b"),
    ("application code", r"^\s*(?:@testable\s+)?import (?:SwiftUI|UIKit|AppKit|Foundation|SwiftData|RealityKit)\b"
                         r"|^\s*import androidx?\.|PRODUCT_BUNDLE[_]IDENTIFIER|<!DOCTYPE[ ]plist"),
    ("private repository", r"github\.com[/:]mmccray/(?!open-antiquity(?![A-Za-z0-9-]))[A-Za-z0-9._-]+"),
)]
DATASET_FIELDS = ("id", "title", "category", "description", "release", "edition", "languages", "coverage",
                  "licenses", "attribution", "links", "sources", "files", "notices")


def validate(root, packs=None):
    """Every problem found, in a fixed order."""
    root = Path(root)
    found = []

    def report(code, where, message):
        found.append(Problem(code, str(where), message))

    check_tree(root, report)
    lock, described, excluded = check_inputs(root, report)
    if lock is not None:
        check_release_files(root, lock, excluded, report)
        check_channels(root, lock, excluded, report)
        check_readme(root, lock, report)
        check_catalog(root, lock, described, excluded, report)
        check_record(root, lock, described, report)
        if packs is not None:
            check_packs(Path(packs), lock, report)
    return sorted(set(found))


def load(path, root, report):
    where = path.relative_to(root)
    try:
        return oa.read_json(path)
    except FileNotFoundError:
        report("missing-file", where, "this file is needed")
    except ValueError as e:
        report("bad-json", where, str(e))
    return None


# ---------------------------------------------------------------- private code and data, large files

def tracked_files(root):
    if (root / ".git").exists():
        out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "-c", "-o", "--exclude-standard"],
                             check=True, stdout=subprocess.PIPE).stdout.decode("utf-8")
        return sorted({n for n in out.split("\0") if n and ((root / n).exists() or (root / n).is_symlink())})
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_symlink() or p.is_file())


def check_tree(root, report):
    for name in tracked_files(root):
        path = root / name
        if path.is_symlink():
            report("private-path", name, "links to other files are not allowed")
            continue
        if path.stat().st_size >= oa.MAX_FILE_SIZE:
            report("file-too-large", name, "%d bytes; files must be smaller than 50 MB" % path.stat().st_size)
            continue
        if name in JOB_FILES:
            report("job-file", name, "a working note; remove it before publishing")
            continue
        if not any(p.fullmatch(name) for p in ALLOWED_PATHS):
            report("private-path", name, "not a kind of file this repository holds (see ALLOWED_PATHS)")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            report("private-content", name, "not a text file")
            continue
        for label, pattern in PRIVATE_CONTENT:
            m = pattern.search(text)
            if m:
                line = text.count("\n", 0, m.start()) + 1
                report("private-content", "%s:%d" % (name, line), label)


# ---------------------------------------------------------------- releases

def check_inputs(root, report):
    releases = load(root / "catalog/releases.json", root, report)
    described = load(root / "catalog/datasets.json", root, report)
    if releases is None or described is None:
        return None, None, None
    try:
        lock = {r["tag"]: dict(r, by_name={a["name"]: a for a in r["assets"]}) for r in releases["releases"]}
        excluded = {e["release"]: e for e in described["excluded"]}
        named = {d["release"] for d in described["datasets"]} | set(excluded)
    except (KeyError, TypeError) as e:
        report("bad-json", "catalog", "releases.json or datasets.json lacks %s" % e)
        return None, None, None
    for tag in sorted(set(lock) - named):
        report("release-missing", tag, "published, but neither described nor excluded in catalog/datasets.json")
    for tag in sorted(named - set(lock)):
        report("release-unknown", tag, "described, but not in catalog/releases.json")
    for tag, e in sorted(excluded.items()):
        if not e.get("reason"):
            report("missing-field", tag, "an excluded release needs a reason")
        if any(d["release"] == tag for d in described["datasets"]):
            report("release-unknown", tag, "both described and excluded")
    return lock, described, excluded


def check_release_files(root, lock, excluded, report):
    for tag, r in sorted(lock.items()):
        for a in r["assets"]:
            if a["size"] >= oa.MAX_FILE_SIZE:
                report("file-too-large", "%s/%s" % (tag, a["name"]), "%d bytes; files must be smaller than 50 MB" % a["size"])
        data = {}
        for name in oa.METADATA_FILES:
            path = root / "catalog/releases" / tag / name
            where = path.relative_to(root)
            if name not in r["by_name"] or not path.exists():
                missing = "credit-missing" if name in oa.NOTICES else "missing-file"
                report(missing, where, "every release needs this file")
                continue
            data[name] = path.read_bytes()
            check_bytes(where, data[name], r["by_name"][name], report)
        if "manifest.json" in data and "manifest.tsv" in data:
            check_manifest(root, tag, r, data, tag in excluded, report)


def check_bytes(where, data, a, report):
    if len(data) != a["size"]:
        report("size-mismatch", where, "%d bytes, published as %d" % (len(data), a["size"]))
    elif oa.sha256_bytes(data) != a["sha256"]:
        report("checksum-mismatch", where, "SHA-256 differs from the published file")


def check_manifest(root, tag, r, data, excluded, report):
    where = "catalog/releases/%s/manifest.json" % tag
    manifest = load(root / where, root, report)
    if manifest is None:
        return
    rows = manifest.get("models", manifest.get("packs"))
    table = csv.DictReader(io.StringIO(data["manifest.tsv"].decode("utf-8")), delimiter="\t", quoting=csv.QUOTE_NONE)
    listed = {t.get("file"): t for t in table}
    if not isinstance(rows, list) or not rows:
        report("missing-field", where, "no packs or models")
        return
    names = set()
    for row in rows:
        name = row.get("file")
        names.add(name)
        at = "%s/%s" % (tag, name)
        if not oa.safe_name(name) or not PACK_NAMES.search(name):
            report("private-path", at, "not a kind of file a release holds")
            continue
        a = r["by_name"].get(name)
        if a is None:
            report("file-unpublished", at, "in the manifest, but not among the published files")
            continue
        if row.get("size") != a["size"]:
            report("size-mismatch", at, "manifest says %s bytes, published file has %s" % (row.get("size"), a["size"]))
        if row.get("sha256") != a["sha256"]:
            report("checksum-mismatch", at, "the manifest's SHA-256 differs from the published file")
        t = listed.get(name)
        if t is None or t.get("sha256") != row.get("sha256") or t.get("size") != str(row.get("size")):
            report("checksum-mismatch", at, "manifest.tsv and manifest.json differ")
        if not excluded:
            for lic in oa.license_ids(row.get("license")):
                check_license(lic, at, report)
    for name in sorted(set(r["by_name"]) - names - set(oa.METADATA_FILES)):
        report("file-unpublished", "%s/%s" % (tag, name), "published, but not in the manifest")


def check_license(name, where, report):
    problem = oa.license_problem(name)
    if problem:
        report("license-" + problem, where, "%r; use PD, CC0, CC BY or CC BY-SA" % (name or "no license"))


# ---------------------------------------------------------------- channels

def check_channels(root, lock, excluded, report):
    paths = sorted((root / "channels").glob("*.json"))
    if not paths:
        report("channel-broken", "channels", "no channels")
    for path in paths:
        c = load(path, root, report)
        if c is None:
            continue
        where = path.relative_to(root)

        def broken(message):
            report("channel-broken", where, message)

        if not isinstance(c, dict) or c.get("schema") != 1 or c.get("channel") != path.stem:
            broken("schema must be 1 and channel must be the file's name")
            continue
        if type(c.get("release")) is not int or c["release"] < 1:
            broken("release must be a whole number from 1")
        url = str(c.get("base_url"))
        tag = url[len(oa.RELEASE_PREFIX):]
        if not url.startswith(oa.RELEASE_PREFIX) or tag not in lock:
            broken("base_url is not a published release: " + url)
            continue
        if tag in excluded:
            broken("points at %s, which is excluded: %s" % (tag, excluded[tag].get("reason")))
        a = lock[tag]["by_name"].get(c.get("manifest"))
        if a is None:
            broken("%s has no file %s" % (tag, c.get("manifest")))
            continue
        if c.get("manifest_size") != a["size"]:
            report("size-mismatch", where, "manifest_size differs from the published manifest")
        if c.get("manifest_sha256") != a["sha256"]:
            report("checksum-mismatch", where, "manifest_sha256 differs from the published manifest")
        if path.stem == "models":  # older readers also use the manifest in the repository's root
            for name in ("manifest.tsv", "manifest.json"):
                copy, published = root / name, lock[tag]["by_name"].get(name)
                if not copy.exists():
                    report("missing-file", name, "the models channel needs it")
                elif published:
                    check_bytes(name, copy.read_bytes(), published, report)


def check_readme(root, lock, report):
    path = root / "README.md"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    for tag in sorted(lock):
        if not re.search(re.escape(oa.RELEASE_PAGE + tag) + r"(?![\w-])", text):
            report("readme-release-missing", "README.md", "does not link to the release " + tag)


# ---------------------------------------------------------------- licenses

def check_record(root, lock, described, report):
    record = load(root / "catalog/licenses.json", root, report)
    try:
        catalog = oa.read_json(root / "catalog/catalog.json")
    except (OSError, ValueError):
        return  # check_catalog reports it
    if record is not None:
        check_licenses.check(root, record, lock, described, catalog, report)


# ---------------------------------------------------------------- catalog

def check_catalog(root, lock, described, excluded, report):
    catalog = load(root / "catalog/catalog.json", root, report)
    if catalog is None:
        return
    try:
        fresh = oa.dump_json(build_catalog.build(root))
    except (KeyError, TypeError, ValueError, StopIteration, OSError, AttributeError) as e:
        report("catalog-stale", "catalog/catalog.json", "cannot be built: %s: %s" % (type(e).__name__, e))
    else:
        if fresh != (root / "catalog/catalog.json").read_text(encoding="utf-8"):
            report("catalog-stale", "catalog/catalog.json", "run: python3 tools/build_catalog.py build")
    if not isinstance(catalog, dict) or catalog.get("schema") != oa.CATALOG_SCHEMA or not isinstance(catalog.get("datasets"), list):
        report("bad-json", "catalog/catalog.json", "schema must be %d, with a list of datasets" % oa.CATALOG_SCHEMA)
        return
    ids = [d.get("id") for d in catalog["datasets"]]
    for i in sorted({str(i) for i in ids if ids.count(i) > 1}):
        report("duplicate-id", i, "two datasets have this id")
    listed = collections.defaultdict(set)
    for d in catalog["datasets"]:
        missing = [k for k in DATASET_FIELDS if k not in d or d[k] in (None, "") or (d[k] == [] and k != "sources")]
        for k in missing:
            code = {"attribution": "credit-missing", "notices": "credit-missing", "licenses": "license-unknown"}.get(k, "missing-field")
            report(code, d.get("id"), "no " + k)
        if missing:
            continue
        check_dataset(d, ids, lock, excluded, report)
        listed[d["release"]].update(f.get("name") for f in d["files"])
    for tag, names in sorted(listed.items()):
        for name in sorted(set(lock.get(tag, {"by_name": {}})["by_name"]) - names - set(oa.METADATA_FILES)):
            report("release-missing", "%s/%s" % (tag, name), "published, but in no dataset")


def check_dataset(d, ids, lock, excluded, report):
    where = d["id"]
    if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*-v\d+$", str(where)):
        report("missing-field", where, "an id is lower-case words and a version, such as rashi-v1")
    if d["category"] not in oa.CATEGORIES:
        report("missing-field", where, "category must be one of " + ", ".join(oa.CATEGORIES))
    if d["release"] not in lock or d["release"] in excluded:
        report("release-unknown", where, "%s is not a release this catalog offers" % d["release"])
        return
    if d.get("superseded_by") and d["superseded_by"] not in ids:
        report("release-unknown", where, "superseded_by names no dataset")
    for lic in d["licenses"]:
        check_license(lic, where, report)

    if not d["sources"]:
        report("credit-missing", where, "no sources")
    for s in d["sources"]:
        at = "%s, source %s" % (where, s.get("id"))
        check_license(s.get("license"), at, report)
        for k in ("title", "by", "credit"):
            if not str(s.get(k) or "").strip():
                report("credit-missing", at, "no " + k)
        if not str(s.get("url") or "").startswith(("https://", "http://")):
            report("credit-missing", at, "no url")
        if not str(s.get("version") or "").strip():
            report("source-unpinned", at, "no version, commit, date or checksum")
        if oa.is_share_alike(s.get("license")) and not any(oa.is_share_alike(x) for x in d["licenses"]):
            report("license-share-alike", at, "made with a share-alike source, so the dataset must be share-alike too")

    links = d["links"]
    methods = links.get("made_by") if isinstance(links, dict) else None
    if not isinstance(methods, list) or any(m not in oa.LINK_METHODS for m in methods) or not links.get("note"):
        report("link-method-missing", where, "links needs a note and made_by, a list of: " + ", ".join(oa.LINK_METHODS))
    elif set(links.get("counts", {})) - set(methods):
        report("link-method-missing", where, "counts names a method that made_by leaves out")

    published = lock[d["release"]]["by_name"]
    for f in d["files"] + d["notices"]:
        check_file(f, d, published, report)
    for f in d["files"]:
        at = "%s/%s" % (where, f.get("name"))
        for lic in f.get("licenses") or [""]:
            check_license(lic, at, report)
        if d["category"] == "models":
            if not str(f.get("attribution") or "").strip():
                report("credit-missing", at, "no maker")
            if not f.get("source_urls") and not f.get("original"):
                report("credit-missing", at, "no source, and not marked as original")


def check_file(f, d, published, report):
    name = f.get("name")
    at = "%s/%s" % (d["id"], name)
    if not oa.safe_name(name):
        report("private-path", at, "not a plain file name")
        return
    if name not in published:
        report("file-unpublished", at, "not among the files published in " + d["release"])
        return
    if f.get("url") != oa.RELEASE_PREFIX + d["release"] + "/" + name:
        report("file-unpublished", at, "url must be the file's address in its release")
    size = f.get("size")
    if type(size) is not int or size != published[name]["size"]:
        report("size-mismatch", at, "size differs from the published file")
    if type(size) is int and size >= oa.MAX_FILE_SIZE:
        report("file-too-large", at, "%d bytes; files must be smaller than 50 MB" % size)
    if f.get("sha256") != published[name]["sha256"]:
        report("checksum-mismatch", at, "SHA-256 differs from the published file")


def check_packs(packs, lock, report):
    """Check files on disk against the published checksums. Files that are not there are skipped."""
    for tag, r in sorted(lock.items()):
        for a in r["assets"]:
            path = packs / tag / a["name"]
            if not path.is_file():
                continue
            size = path.stat().st_size
            if size != a["size"]:
                report("size-mismatch", "%s/%s" % (tag, a["name"]), "%d bytes, published as %d" % (size, a["size"]))
            elif oa.sha256_file(path) != a["sha256"]:
                report("checksum-mismatch", "%s/%s" % (tag, a["name"]), "SHA-256 differs from the published file")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("root", nargs="?", type=Path, default=ROOT)
    p.add_argument("--strict", action="store_true")
    p.add_argument("--packs", type=Path)
    args = p.parse_args(argv)
    problems = validate(args.root, args.packs)
    errors = 0
    for x in problems:
        warning = x.code in WARNINGS and not args.strict
        errors += not warning
        print("%s %s: %s: %s" % ("warning" if warning else "error", x.code, x.where, x.message))
    print("%d error(s), %d warning(s)" % (errors, len(problems) - errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
