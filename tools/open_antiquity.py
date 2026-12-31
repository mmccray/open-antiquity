#!/usr/bin/env python3
"""List the Open Antiquity datasets, and download and verify one of them.

  python3 tools/open_antiquity.py list
  python3 tools/open_antiquity.py show rashi-v1
  python3 tools/open_antiquity.py download rashi-v1 --unpack
  python3 tools/open_antiquity.py download models-v2 --file lion.usdz
  python3 tools/open_antiquity.py verify rashi-v1

Needs Python 3.9 or later and nothing else. Only "download" uses the network.
"""
import argparse
import http.client
import lzma
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oalib as oa  # noqa: E402

CATALOG = Path(__file__).resolve().parent.parent / "catalog/catalog.json"
BLOCK = 1 << 16


class Failure(Exception):
    """A problem to tell the user about, without a traceback."""


def load_catalog(path):
    try:
        catalog = oa.read_json(path)
    except (OSError, ValueError) as e:
        raise Failure("cannot read the catalog: %s" % e)
    if catalog.get("schema") != oa.CATALOG_SCHEMA:
        raise Failure("this tool reads catalog schema %d only" % oa.CATALOG_SCHEMA)
    return catalog


def find(catalog, id):
    for d in catalog["datasets"]:
        if d["id"] == id:
            return d
    for e in catalog["excluded"]:
        if e["release"] == id:
            raise Failure("%s is not offered: %s" % (id, e["reason"]))
    raise Failure('no dataset is called %s; "list" shows them all' % id)


def choose(d, names):
    """The files to fetch: the ones asked for, or all, and always the credits and licenses."""
    known = {f["name"]: f for f in d["files"]}
    for n in names or []:
        if n not in known:
            raise Failure('%s has no file %s; "show %s" lists them' % (d["id"], n, d["id"]))
    files = [known[n] for n in dict.fromkeys(names)] if names else d["files"]
    for f in files + d["notices"]:
        if not oa.safe_name(f["name"]) or not f["url"].startswith(oa.RELEASE_PREFIX):
            raise Failure("the catalog has an unsafe file name or address: %s" % f["name"])
    return files, d["notices"]


def matches(path, size, sha256):
    return path.is_file() and path.stat().st_size == size and oa.sha256_file(path) == sha256


def fetch(f, folder, opener, force=False):
    """Download one file. It appears under its own name only once its size and checksum are right."""
    target = folder / f["name"]
    if matches(target, f["size"], f["sha256"]):
        return "already here"
    if target.exists() and not force:
        raise Failure("%s is there but differs from the published file; use --force to replace it" % target)
    part = folder / (f["name"] + ".part")
    try:
        got = 0
        with opener(f["url"], timeout=60) as r, open(part, "wb") as out:
            while got <= f["size"]:
                block = r.read(BLOCK)
                if not block:
                    break
                got += len(block)
                out.write(block)
        if got != f["size"]:
            raise Failure("%s: wrong size, expected %d bytes" % (f["name"], f["size"]))
        if oa.sha256_file(part) != f["sha256"]:
            raise Failure("%s: checksum mismatch; the file was not kept" % f["name"])
        os.replace(part, target)
    except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
        raise Failure("%s: %s" % (f["name"], e))
    finally:
        if part.exists():
            part.unlink()
    return "downloaded and verified"


def unpack(f, folder, force=False):
    if "unpacked_sha256" not in f or not f["name"].endswith(".xz"):
        return None
    target = folder / f["name"][:-3]
    if matches(target, f["unpacked_size"], f["unpacked_sha256"]):
        return "already unpacked"
    if target.exists() and not force:
        raise Failure("%s is there but differs from the published file; use --force to replace it" % target)
    part = folder / (target.name + ".part")
    try:
        with lzma.open(folder / f["name"]) as r:
            data = r.read(f["unpacked_size"] + 1)
        if len(data) != f["unpacked_size"] or oa.sha256_bytes(data) != f["unpacked_sha256"]:
            raise Failure("%s: checksum mismatch after unpacking" % f["name"])
        part.write_bytes(data)
        os.replace(part, target)
    except (lzma.LZMAError, EOFError, OSError) as e:
        raise Failure("%s: cannot unpack: %s" % (f["name"], e))
    finally:
        if part.exists():
            part.unlink()
    return "unpacked to " + target.name


def human(size):
    return "%.1f MB" % (size / 1e6) if size >= 1e5 else "%.1f kB" % (size / 1e3)


def cmd_list(catalog, args):
    rows = [d for d in catalog["datasets"] if args.category in (None, d["category"])]
    for d in rows:
        print("%-20s %-11s %9s  %-27s %s" % (
            d["id"], d["category"], human(d["total_size"]), " + ".join(d["licenses"]), d["title"]))


def cmd_show(catalog, args):
    d = find(catalog, args.id)
    links = d["links"]
    made = ", ".join("%s%s" % (m, " (%d)" % links["counts"][m] if m in links.get("counts", {}) else "") for m in links["made_by"])
    for name, value in (
            ("Title", d["title"]), ("About", d["description"]), ("Edition", d["edition"]),
            ("Languages", ", ".join(d["languages"])), ("Coverage", d["coverage"]["summary"]),
            ("Version", "%s, published %s" % (d["release"], d["published"])), ("Newer version", d.get("superseded_by")),
            ("Licenses", " + ".join(d["licenses"])), ("License note", d.get("license_note")),
            ("Credit", d["attribution"]), ("Links made by", made or "no links"), ("About the links", links["note"]),
            ("Page", d["release_url"])):
        if value:
            print("%-16s %s" % (name, value))
    for n in d["notes"]:
        print("%-16s %s" % ("Note", n))
    print("Sources")
    for s in d["sources"]:
        print("  %s [%s] %s" % (s["title"], s["license"], s["url"]))
    print("Files")
    for f in d["files"]:
        print("  %-32s %9s  %s" % (f["name"], human(f["size"]), f["title"]))


def cmd_download(catalog, args, opener):
    d = find(catalog, args.id)
    files, notices = choose(d, args.file)
    folder = args.dest / d["id"]
    folder.mkdir(parents=True, exist_ok=True)
    print("%s: %d file(s), %s, %s" % (d["id"], len(files), human(sum(f["size"] for f in files)), " + ".join(d["licenses"])))
    for f in notices + files:
        print("  %s: %s" % (f["name"], fetch(f, folder, opener, args.force)))
        if args.unpack:
            done = unpack(f, folder, args.force)
            if done:
                print("  %s: %s" % (f["name"], done))
    print("Saved in %s. If you pass the data on, include ATTRIBUTION.md and LICENSES.txt." % folder)


def cmd_verify(catalog, args):
    d = find(catalog, args.id)
    files, notices = choose(d, args.file)
    folder = args.dest / d["id"]
    bad = [f["name"] for f in notices + files if not matches(folder / f["name"], f["size"], f["sha256"])]
    if bad:
        raise Failure("missing or different in %s: %s" % (folder, ", ".join(bad)))
    print("%s: all %d files match the catalog" % (d["id"], len(files) + len(notices)))


def main(argv=None, opener=urllib.request.urlopen):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--catalog", type=Path, default=CATALOG, help="another catalog.json to read")
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("list", help="one line for each dataset")
    a.add_argument("--category", choices=oa.CATEGORIES)
    a = sub.add_parser("show", help="everything about one dataset")
    a.add_argument("id")
    for name, text in (("download", "download one dataset and check it"), ("verify", "check a dataset already downloaded")):
        a = sub.add_parser(name, help=text)
        a.add_argument("id")
        a.add_argument("--file", action="append", metavar="NAME", help="only this file; may be repeated")
        a.add_argument("--dest", type=Path, default=Path("open-antiquity-data"), help="default: %(default)s")
        if name == "download":
            a.add_argument("--unpack", action="store_true", help="also unpack .xz files")
            a.add_argument("--force", action="store_true", help="replace files that differ")
    args = p.parse_args(argv)
    try:
        catalog = load_catalog(args.catalog)
        if args.command == "download":
            cmd_download(catalog, args, opener)
        else:
            {"list": cmd_list, "show": cmd_show, "verify": cmd_verify}[args.command](catalog, args)
    except Failure as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
