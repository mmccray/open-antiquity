#!/usr/bin/env python3
"""Build catalog/catalog.json. See docs/CATALOG.md.

  build           write catalog/catalog.json from the files in this repository (no network)
  build --check   only say whether it is up to date
  fetch           record the published releases and their metadata files (network)
  facts           read links, sources and coverage out of downloaded packs (no network)
"""
import argparse
import collections
import contextlib
import json
import lzma
import re
import sqlite3
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oalib as oa  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
METHOD_NAMES = {"ai-generated": "ai", "automatic": "automatic"}


# ---------------------------------------------------------------- build

def build(root):
    """The catalog as a value. The same input files always give the same result."""
    root = Path(root)
    described = oa.read_json(root / "catalog/datasets.json")
    facts = oa.read_json(root / "catalog/facts.json")
    lock = {r["tag"]: r for r in oa.read_json(root / "catalog/releases.json")["releases"]}
    channels = channel_releases(root)
    datasets = [
        dataset(root, d, lock[d["release"]], facts.get(d["release"], {}), channels.get(d["release"]))
        for d in described["datasets"]
    ]
    excluded = []
    for e in described["excluded"]:
        r = lock[e["release"]]
        excluded.append(dict(e, release_url=oa.RELEASE_PAGE + e["release"], published=r["published"]))
    return {
        "schema": oa.CATALOG_SCHEMA,
        "generated_by": "tools/build_catalog.py; do not edit by hand",
        "repository": "https://github.com/" + oa.REPOSITORY,
        "datasets": datasets,
        "excluded": excluded,
    }


def channel_releases(root):
    out = {}
    for path in sorted((Path(root) / "channels").glob("*.json")):
        try:
            c = oa.read_json(path)
            out[c["base_url"].rsplit("/", 1)[-1]] = c["channel"]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue  # the validator reports a broken channel
    return out


def dataset(root, d, release, facts, channel):
    tag = d["release"]
    manifest = oa.read_json(Path(root) / "catalog/releases" / tag / "manifest.json")
    models = "models" in manifest
    rows = manifest["models"] if models else manifest["packs"]
    if d.get("packs"):
        rows = [r for r in rows if (r.get("id") or r.get("region")) in d["packs"]]
        if len(rows) != len(d["packs"]):
            raise ValueError("%s: a pack it names is not in the manifest of %s" % (d["id"], tag))
    files = [file_entry(tag, r, models, d, facts.get("files", {}).get(r["file"], {})) for r in rows]

    licenses = list(d.get("licenses") or [])
    if not licenses:
        for r in rows:
            licenses += [x for x in oa.license_ids(r["license"]) if x not in licenses]
    used = {s for f in files for s in f.get("sources", [])}
    sources = [s for s in facts.get("sources", []) if s["id"] in used] + d.get("sources", [])

    counts = collections.Counter()
    for f in files:
        counts.update(f.get("links", {}))
    links = dict(d["links"])
    if counts:
        links["made_by"] = [m for m in oa.LINK_METHODS if counts[m] or m in links.get("made_by", [])]
        links["counts"] = {m: counts[m] for m in oa.LINK_METHODS if counts[m]}

    coverage = dict(d["coverage"])
    verses = [f["verses"] for f in files if "verses" in f]
    if verses and len(verses) == len(files):
        coverage["books"] = sum(f["books"] for f in files)
        coverage["verses"] = sum(verses)
    if models:
        coverage["models"] = len(files)

    out = {
        "id": d["id"],
        "title": d["title"],
        "category": d["category"],
        "description": d["description"],
        "release": tag,
        "version": int(re.search(r"-v(\d+)$", tag).group(1)),
        "published": release["published"],
        "release_url": oa.RELEASE_PAGE + tag,
        "channel": channel,
        "superseded_by": d.get("superseded_by"),
        "edition": d["edition"],
        "languages": d["languages"],
        "coverage": coverage,
        "licenses": licenses,
        "published_license": "; ".join(dict.fromkeys(r["license"] for r in rows)),
        "attribution": d["attribution"],
        "links": links,
        "sources": sources,
        "notes": d.get("notes", []),
        "total_size": sum(f["size"] for f in files),
        "files": files,
        "notices": [asset(tag, release, n) for n in oa.NOTICES],
    }
    for key in ("license_note", "license_status"):
        if d.get(key):
            out[key] = d[key]
    return out


def file_entry(tag, row, models, d, facts):
    out = {
        "name": row["file"],
        "title": row["title"],
        "url": oa.RELEASE_PREFIX + tag + "/" + row["url"],
        "size": row["size"],
        "sha256": row["sha256"],
        "licenses": d.get("licenses") or oa.license_ids(row["license"]),
    }
    if "unpacked" in row:
        out["unpacked_size"] = row["unpacked"]
        out["unpacked_sha256"] = row["unpacked_sha256"]
    if models:
        out["group"] = row["pack"]
        out["attribution"] = row["author"]
        out["source_urls"] = row["source_url"].split()
        out["original"] = not row["source_url"] and row["author"] in d["original_authors"]
    for key in ("books", "verses", "sources", "links"):
        if key in facts:
            out[key] = facts[key]
    return out


def asset(tag, release, name):
    a = next(a for a in release["assets"] if a["name"] == name)
    return {"name": name, "url": oa.RELEASE_PREFIX + tag + "/" + name, "size": a["size"], "sha256": a["sha256"]}


# ---------------------------------------------------------------- fetch

def lock_releases(raw, old):
    """The release list from GitHub's answer. A published file that changed is an error."""
    before = {r["tag"]: {a["name"]: a["sha256"] for a in r["assets"]} for r in old}
    out = []
    for r in sorted((r for r in raw if not r["draft"]), key=lambda r: (r["published_at"], r["tag_name"])):
        assets = []
        for a in sorted(r["assets"], key=lambda a: a["name"]):
            digest = a.get("digest") or ""
            if not digest.startswith("sha256:"):
                raise ValueError("%s/%s has no published SHA-256" % (r["tag_name"], a["name"]))
            assets.append({"name": a["name"], "size": a["size"], "sha256": digest[7:]})
        now = {a["name"]: a["sha256"] for a in assets}
        for name, digest in before.pop(r["tag_name"], {}).items():
            if now.get(name) != digest:
                raise ValueError("published file changed or removed: %s/%s" % (r["tag_name"], name))
        out.append({"tag": r["tag_name"], "published": r["published_at"][:10], "title": r.get("name") or "",
                    "description": (r.get("body") or "").replace("\r\n", "\n"), "assets": assets})
    if before:
        raise ValueError("published release removed: " + ", ".join(sorted(before)))
    return out


def fetch(root, opener=urllib.request.urlopen):
    root = Path(root)
    path = root / "catalog/releases.json"
    old = oa.read_json(path)["releases"] if path.exists() else []
    raw, page = [], 1
    while True:
        url = "https://api.github.com/repos/%s/releases?per_page=100&page=%d" % (oa.REPOSITORY, page)
        with opener(url, timeout=60) as f:
            part = json.loads(f.read())
        raw += part
        if len(part) < 100:
            break
        page += 1
    lock = lock_releases(raw, old)
    for r in lock:
        for a in r["assets"]:
            if a["name"] not in oa.METADATA_FILES:
                continue
            with opener(oa.RELEASE_PREFIX + r["tag"] + "/" + a["name"], timeout=60) as f:
                data = f.read(a["size"] + 1)
            if len(data) != a["size"] or oa.sha256_bytes(data) != a["sha256"]:
                raise ValueError("checksum mismatch: %s/%s" % (r["tag"], a["name"]))
            target = root / "catalog/releases" / r["tag"] / a["name"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    path.write_text(oa.dump_json({"schema": 1, "releases": lock}), encoding="utf-8")


# ---------------------------------------------------------------- facts

def extract_facts(root, packs):
    """Read what each pack says about itself. packs holds one folder a release, as published."""
    out = {}
    for r in oa.read_json(Path(root) / "catalog/releases.json")["releases"]:
        tag, files, sources = r["tag"], {}, {}
        for a in r["assets"]:
            path = Path(packs) / tag / a["name"]
            if not a["name"].endswith((".sqlite.xz", ".zip")):
                continue
            if oa.sha256_file(path) != a["sha256"]:
                raise ValueError("checksum mismatch: %s" % path)
            found = zip_facts(path) if a["name"].endswith(".zip") else pack_facts(path)
            for s in found.pop("source_rows", []):
                merge_source(tag, sources, s)
            files[a["name"]] = found
        if files:
            out[tag] = {"sources": [sources[k] for k in sorted(sources)], "files": files}
    return out


def merge_source(tag, sources, s):
    """Files of one release may say different things about what was changed; nothing else may differ."""
    kept = sources.setdefault(s["id"], dict(s))
    rest = lambda x: {k: v for k, v in x.items() if k != "changes"}  # noqa: E731
    if rest(kept) != rest(s):
        raise ValueError("%s: two sources are called %s" % (tag, s["id"]))
    changes = [x["changes"] for x in (kept, s) if x.get("changes")]
    if len(changes) == 2 and changes[1] not in changes[0].split(" | "):
        kept["changes"] = " | ".join(changes)


def source_row(id, title, by, license, url, version, credit, changes="", pins=()):
    out = {"id": id, "title": title, "by": by, "license": oa.license_id(license), "published_license": license,
           "url": url, "version": version, "credit": credit}
    if changes:
        out["changes"] = changes
    if pins:
        out["pins"] = list(pins)
    return out


def zip_facts(path):
    with zipfile.ZipFile(path) as z:
        if "build.json" not in z.namelist():
            return {}
        b = json.loads(z.read("build.json"))
    rows = []
    for key, s in sorted(b["sources"].items()):
        pins = [{"name": i["path"], "url": i["url"], "sha256": i["sha256"]} for i in b["inputs"] if i["source"] == key]
        rows.append(source_row(key, s["title"], s["title"], s["license"], s["url"],
                               "the %d files pinned here" % len(pins), s["title"], s["changes"], pins))
    return {"sources": [r["id"] for r in rows], "source_rows": rows}


def pack_facts(path):
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "pack.sqlite"
        db.write_bytes(lzma.decompress(Path(path).read_bytes()))
        with contextlib.closing(sqlite3.connect("file:%s?mode=ro" % db, uri=True)) as c:
            return database_facts(c)


def database_facts(c):
    tables = {name: [r[1] for r in c.execute('pragma table_info("%s")' % name)]
              for (name,) in c.execute("select name from sqlite_master where type='table'")}
    meta = dict(c.execute("select key, value from meta")) if "meta" in tables else {}
    out, links, rows = {}, collections.Counter(), []

    if "renders" in tables:  # word studies: every link says how it was made
        methods = {i: METHOD_NAMES[m] for i, m in c.execute("select id, method from made")}
        for t in ("renders", "fits", "comments", "cites", "tagged", "leads"):
            for made, n in c.execute("select made, count(*) from %s group by made" % t):
                links[methods[made]] += n
        out["books"] = c.execute("select count(distinct verse / 1000000) from word").fetchone()[0]
        out["verses"] = c.execute("select count(distinct verse) from word").fetchone()[0]
        for i, title, by, lic, url, version, credit, changes in c.execute(
                "select id, title, author, license, url, version, credit, changes from source order by id"):
            rows.append(source_row(i, title, by, lic, url, version, credit, changes))
    elif "aligned" in tables:  # parallel passages
        methods = {i: METHOD_NAMES.get(m, "unstated") for i, m in c.execute("select id, method from made")}
        for t in ("pair", "aligned"):
            for made, n in c.execute("select made, count(*) from %s group by made" % t):
                links[methods[made]] += n
    elif meta.get("id") == "philo":
        for kind, n in c.execute("select kind, count(*) from citation group by kind"):
            links["published" if kind == "source" else "automatic"] += n
    elif meta.get("id") in ("bsb", "kjv"):  # an English Bible in the numbers of the Hebrew and Greek
        for basis, n in c.execute("select basis, count(*) from map where miqra is not null group by basis"):
            links["ai" if basis == "read" else "automatic"] += n
        if "word" in tables:  # the translators' own tables say which English is whose; a program found the word in Miqra
            links["published"] = c.execute("select count(*) from word where start is not null").fetchone()[0]
            links["automatic"] += c.execute("select count(*) from link").fetchone()[0]
        out["books"] = c.execute("select count(*) from book").fetchone()[0]
        out["verses"] = c.execute("select count(*) from verse").fetchone()[0]
        for file, title, url, retrieved, sha, lic, credit in c.execute(
                "select file, title, url, retrieved, sha256, license, credit from source order by file"):
            rows.append(source_row(file, title, credit, lic, url, "retrieved " + retrieved, credit,
                                   pins=[{"name": file, "url": url, "sha256": sha}]))
    elif meta.get("id") in ("hebrew-dictionary", "hebrew-dictionary-onkelos", "hebrew-dictionary-septuagint"):
        for t in ("explains", "fits", "rendering"):
            for method, n in c.execute("select method, count(*) from %s group by method" % t):
                links[METHOD_NAMES.get(method, "unstated")] += n
        for i, title, by, lic, url, version, credit, changes in c.execute(
                "select id, title, author, license, url, version, attribution, changes from source order by id"):
            rows.append(source_row(i, title, by, lic, url, version, credit, changes))
    elif meta.get("id") == "field-guide":
        for how, n in c.execute("select how, count(*) from ref group by how"):
            links["automatic" if how else "published"] += n
        for name, credit, lic, url, version, sha in c.execute(
                "select file, credit, license, url, version, sha256 from source order by id"):
            rows.append(source_row(name, name, credit, lic, url, version, credit,
                                   pins=[{"name": name, "url": url, "sha256": sha}]))
    elif meta.get("id") == "related-passages":
        links["published"] = c.execute("select count(*) from link").fetchone()[0]
        for i, name, credit, lic, url, version, sha, changes in c.execute(
                "select id, name, credit, license, url, version, sha256, changes from source order by id"):
            rows.append(source_row("related-%d" % i, name, credit, lic, url, version + ", sha256 " + sha, credit, changes))
    elif meta.get("id") == "who-is-he":
        links["published"] = c.execute("select count(*) from link").fetchone()[0]
    elif meta.get("id") == "textual-notes":
        links["published"] = c.execute("select count(*) from note_verse").fetchone()[0]
    elif meta.get("id") == "rashi-words":
        links["automatic"] = c.execute("select count(*) from link").fetchone()[0]
    elif meta.get("id") == "rashi":
        for i, title, lic, url in c.execute("select id, title, license, source from edition order by id"):
            pins = [{"name": "%s (%s)" % (book, lang), "url": u, "sha256": s} for lang in ("hebrew", "english")
                    for book, u, s in c.execute(
                        "select english, {0}_url, {0}_sha256 from book where {0}_edition = ? order by id".format(lang), (i,))]
            rows.append(source_row("rashi-edition-%d" % i, title, "Sefaria", lic, url, "the %d files pinned here" % len(pins),
                                   title + ", from Sefaria.org", pins=pins))
    elif meta.get("edition") == "salkinson":
        for (analysis,) in c.execute("select analysis from verses"):
            links["automatic"] += sum(w.split("\t")[-1] == "auto" for w in analysis.replace("|", "\n").split("\n"))
    if "books" in tables and "verses" in tables:
        out["books"] = c.execute("select count(distinct book_id) from verses").fetchone()[0]
        out["verses"] = c.execute("select count(*) from verses").fetchone()[0]

    if links:
        out["links"] = {m: links[m] for m in oa.LINK_METHODS if links[m]}
    if rows:
        out["sources"] = [r["id"] for r in rows]
        out["source_rows"] = rows
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--check", action="store_true")
    sub.add_parser("fetch")
    f = sub.add_parser("facts")
    f.add_argument("--packs", type=Path, required=True, help="folder with one folder a release, as published")
    f.add_argument("--check", action="store_true")
    args = p.parse_args(argv)
    if args.command == "fetch":
        fetch(args.root)
        return 0
    if args.command == "build":
        path, text = args.root / "catalog/catalog.json", oa.dump_json(build(args.root))
    else:
        path, text = args.root / "catalog/facts.json", oa.dump_json(extract_facts(args.root, args.packs))
    if args.check:
        same = path.exists() and path.read_text(encoding="utf-8") == text
        print("%s is %s" % (path.name, "up to date" if same else "out of date"))
        return 0 if same else 1
    path.write_text(text, encoding="utf-8")
    print("wrote %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
