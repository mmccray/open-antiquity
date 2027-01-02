#!/usr/bin/env python3
"""Deterministic release comparison and review report for Open Antiquity datasets.

Compares two versions of a dataset (by catalog dataset ID, release tag, or local
pack directory), verifies checksums and archive path safety, diffs metadata and
records across split packs, flags integrity/policy violations, always surfaces
records needing review, and writes deterministic JSON and Markdown reports with
a bounded, reproducible stratified sample.

Standard library only; works offline; never modifies input datasets.
"""
import argparse
import collections
import csv
import gzip
import hashlib
import json
import lzma
import random
import re
import sqlite3
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
INTEGRITY_DIR = ROOT / "integrity"

sys.path.insert(0, str(TOOLS_DIR))
sys.path.insert(0, str(INTEGRITY_DIR))

import oalib as oa  # noqa: E402
import readers as integrity_readers  # noqa: E402
import english as _english_mod  # noqa: F401,E402
import hebrew_dictionary as _hd_mod  # noqa: F401,E402
import peshitta as _peshitta_mod  # noqa: F401,E402

DEFAULT_SEED = 20270102
DEFAULT_SAMPLE_SIZE = 50
TEXT_PREVIEW_LEN = 120

SPEAKER_KEYS = {"claimant", "speaker", "on", "to"}
UNCERTAINTY_KEYS = {"sure", "confidence", "certain", "certainty", "doubtful", "rating", "level", "status"}
REVIEW_KEYS = {"reviewed", "review_status", "approved", "status", "method", "maker"}
LICENSE_SOURCE_KEYS = {
    "license", "text_license", "source", "author", "maker", "credit",
    "attribution", "url", "license_url", "version", "changes", "gloss_label",
}

UNCERTAIN_VALUES = {"0", "false", "no", "low", "uncertain", "doubtful", "medium", "unreviewed", "needs_review", "pending"}
AI_UNSTATED_METHODS = {"ai", "unstated"}

PACK_SUFFIXES = (".sqlite", ".sqlite.xz", ".jsonl", ".jsonl.gz")


class CompareError(Exception):
    """Input, path-safety, or checksum error (exit code 1)."""


Record = collections.namedtuple("Record", "stream ident labels shown texts pack")


def safe_archive_member(name):
    """Return True if a zip/archive member path is safe (no traversal, no absolute path, no backslash)."""
    if not isinstance(name, str) or not name or "\\" in name or "\x00" in name:
        return False
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        return False
    parts = Path(name).parts
    if any(p in ("", ".", "..") for p in parts):
        return False
    return True


def check_zip_safety(zip_path):
    """Verify that a zip archive has no unsafe member paths or symlinks."""
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for info in zf.infolist():
                if not safe_archive_member(info.filename):
                    raise CompareError(f"unsafe archive path in {zip_path.name}: {info.filename!r}")
                # Unix symlink bit in external_attr (0o120000 << 16)
                mode = (info.external_attr >> 16) & 0o170000
                if mode == 0o120000:
                    raise CompareError(f"unsafe symlink in {zip_path.name}: {info.filename!r}")
    except zipfile.BadZipFile as exc:
        raise CompareError(f"invalid zip archive {zip_path.name}: {exc}") from exc


def load_catalog(catalog_path):
    try:
        data = oa.read_json(catalog_path)
    except (OSError, ValueError) as exc:
        raise CompareError(f"cannot read catalog {catalog_path}: {exc}") from exc
    if data.get("schema") != oa.CATALOG_SCHEMA:
        raise CompareError(f"unsupported catalog schema in {catalog_path}: {data.get('schema')}")
    return data


def find_catalog_entry(catalog, target):
    """Return (kind, entry_dict) for a dataset id or release tag, or (None, None)."""
    for d in catalog.get("datasets", []):
        if d.get("id") == target:
            return "dataset", d
    for e in catalog.get("excluded", []):
        if e.get("release") == target:
            return "excluded", e
    matches = [d for d in catalog.get("datasets", []) if d.get("release") == target]
    if len(matches) == 1:
        return "dataset", matches[0]
    if len(matches) > 1:
        return "release", {"release": target, "datasets": matches}
    return None, None


def read_manifest_tsv(path):
    if not path.is_file():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def read_manifest_json(path):
    if not path.is_file():
        return None
    try:
        return oa.read_json(path)
    except (OSError, ValueError) as exc:
        raise CompareError(f"invalid manifest.json at {path}: {exc}") from exc


def resolve_target(target, packs_dir, catalog, root, side_label):
    """Resolve a target (dataset id, release tag, or directory path) into a descriptor dict."""
    target_path = Path(target)
    if target_path.exists():
        if not target_path.is_dir():
            raise CompareError(f"{side_label} target {target} exists but is not a directory")
        folder = target_path.resolve()
        kind, entry = find_catalog_entry(catalog, folder.name)
        release_dir = folder if (folder / "manifest.tsv").is_file() else None
        if release_dir is None and entry and entry.get("release"):
            cand = root / "catalog/releases" / entry["release"]
            if cand.is_dir():
                release_dir = cand
        return {
            "target": target,
            "kind": kind or "directory",
            "entry": entry,
            "release": (entry or {}).get("release") or folder.name,
            "packs_dir": folder,
            "release_dir": release_dir,
        }

    kind, entry = find_catalog_entry(catalog, target)
    release_tag = None
    if kind in ("dataset", "excluded"):
        release_tag = entry.get("release")
    elif kind == "release":
        release_tag = entry["release"]
    elif (root / "catalog/releases" / target).is_dir():
        kind = "release_tag"
        release_tag = target

    if kind is None:
        raise CompareError(f"{side_label} target {target!r} is neither an existing directory nor a known catalog/release ID")

    release_dir = (root / "catalog/releases" / release_tag) if release_tag else None
    if release_dir is not None and not release_dir.is_dir():
        release_dir = None

    resolved_packs = None
    if packs_dir is not None:
        p = Path(packs_dir)
        if not p.is_dir():
            raise CompareError(f"--{side_label}-packs directory does not exist: {packs_dir}")
        resolved_packs = p.resolve()
    else:
        for cand in (
            root / "open-antiquity-data" / target,
            root / "open-antiquity-data" / (release_tag or target),
        ):
            if cand.is_dir():
                resolved_packs = cand.resolve()
                break

    return {
        "target": target,
        "kind": kind,
        "entry": entry,
        "release": release_tag or target,
        "packs_dir": resolved_packs,
        "release_dir": release_dir,
    }


def verify_and_collect_files(desc, verify_checksums=True):
    """Verify filenames, archive safety, and checksums for a resolved target.

    Returns (file_records_list, manifest_rows, notices_hashes).
    """
    packs_dir = desc["packs_dir"]
    release_dir = desc["release_dir"]
    entry = desc["entry"]

    manifest_rows = []
    if packs_dir and (packs_dir / "manifest.tsv").is_file():
        manifest_rows = read_manifest_tsv(packs_dir / "manifest.tsv")
    elif release_dir and (release_dir / "manifest.tsv").is_file():
        manifest_rows = read_manifest_tsv(release_dir / "manifest.tsv")

    # Validate names in manifest_rows and catalog entry
    for row in manifest_rows:
        fname = row.get("file", "")
        if fname and not oa.safe_name(fname):
            raise CompareError(f"unsafe file name in manifest.tsv: {fname!r}")
        unpacked_name = row.get("unpacked", "")
        if unpacked_name and not oa.safe_name(unpacked_name):
            raise CompareError(f"unsafe unpacked name in manifest.tsv: {unpacked_name!r}")

    if entry and "files" in entry:
        for f in entry["files"]:
            if not oa.safe_name(f.get("name", "")):
                raise CompareError(f"unsafe file name in catalog: {f.get('name')!r}")

    notices = {}
    notice_dir = packs_dir if (packs_dir and any((packs_dir / n).is_file() for n in oa.NOTICES)) else release_dir
    if notice_dir:
        for n in oa.NOTICES:
            np = notice_dir / n
            if np.is_file():
                notices[n] = oa.sha256_file(np)

    if not packs_dir:
        return [], manifest_rows, notices

    # Check zip safety for any .zip in packs_dir
    for zp in sorted(packs_dir.glob("*.zip")):
        check_zip_safety(zp)

    # Build expected checksum map from catalog entry and/or manifest_rows
    expected = {}
    if entry and "files" in entry:
        for f in entry["files"]:
            expected[f["name"]] = {
                "size": f.get("size"),
                "sha256": f.get("sha256"),
                "unpacked_size": f.get("unpacked_size"),
                "unpacked_sha256": f.get("unpacked_sha256"),
            }
    for row in manifest_rows:
        fname = row.get("file")
        if not fname:
            continue
        rec = expected.setdefault(fname, {})
        if row.get("size") and rec.get("size") is None:
            rec["size"] = int(row["size"])
        if row.get("sha256") and rec.get("sha256") is None:
            rec["sha256"] = row["sha256"]
        if row.get("unpacked_sha256") and rec.get("unpacked_sha256") is None:
            rec["unpacked_sha256"] = row["unpacked_sha256"]

    verified_files = []
    if verify_checksums and expected:
        for fname, exp in sorted(expected.items()):
            fpath = packs_dir / fname
            if not fpath.is_file():
                # Allow unpacked file if .xz was removed, or skip if partial subset
                if fname.endswith(".xz") and (packs_dir / fname[:-3]).is_file():
                    upath = packs_dir / fname[:-3]
                    actual_sha = oa.sha256_file(upath)
                    if exp.get("unpacked_sha256") and actual_sha != exp["unpacked_sha256"]:
                        raise CompareError(f"checksum mismatch for {upath}: expected {exp['unpacked_sha256']}, got {actual_sha}")
                    verified_files.append({"name": upath.name, "size": upath.stat().st_size, "sha256": actual_sha})
                continue
            actual_size = fpath.stat().st_size
            if exp.get("size") is not None and actual_size != exp["size"]:
                raise CompareError(f"size mismatch for {fpath}: expected {exp['size']}, got {actual_size}")
            actual_sha = oa.sha256_file(fpath)
            if exp.get("sha256") and actual_sha != exp["sha256"]:
                raise CompareError(f"checksum mismatch for {fpath}: expected {exp['sha256']}, got {actual_sha}")
            verified_files.append({"name": fname, "size": actual_size, "sha256": actual_sha})
            if fname.endswith(".xz") and (packs_dir / fname[:-3]).is_file():
                upath = packs_dir / fname[:-3]
                usha = oa.sha256_file(upath)
                if exp.get("unpacked_sha256") and usha != exp["unpacked_sha256"]:
                    raise CompareError(f"checksum mismatch for unpacked {upath}: expected {exp['unpacked_sha256']}, got {usha}")

    return verified_files, manifest_rows, notices


def infer_reader(pack_path, root, explicit_reader=None, registry_packs=None):
    """Infer the integrity reader name for a pack file or directory."""
    if explicit_reader:
        if explicit_reader not in integrity_readers.READERS:
            raise CompareError(f"unknown reader {explicit_reader!r}; known: {', '.join(sorted(integrity_readers.READERS))}")
        return explicit_reader

    path = Path(pack_path)
    if path.is_dir():
        if list(path.glob("*.tsv")):
            return "tables"
        if list(path.glob("*.jsonl")):
            return "rows"
        return None

    stem = re.sub(r"\.(sqlite(\.xz)?|jsonl(\.gz)?)$", "", path.name)
    if registry_packs and stem in registry_packs:
        return registry_packs[stem]["reader"]

    # Prefix/pattern inference for staged or split packs
    if stem.startswith("linked"):
        return "linked"
    if stem.startswith("hebrew-dictionary"):
        return "hebrew-dictionary"
    if stem.startswith("peshitta"):
        return "peshitta"
    if stem.startswith(("bsb", "kjv")):
        return "english"
    if "philo" in stem:
        return "philo"
    if "hexapla" in stem:
        return "hexapla"
    if stem.startswith("rashi-words"):
        return "rashi-words"
    if stem.startswith("rashi"):
        return "rashi"
    if stem.startswith("nt-"):
        return "nt"

    if path.name.endswith((".jsonl", ".jsonl.gz")):
        return "peshitta" if "peshitta" in path.name else "rows"
    if path.name.endswith(".tsv"):
        return "tables"

    # Inspect SQLite table names read-only as fallback
    if path.name.endswith((".sqlite", ".sqlite.xz")):
        with unpacked_readonly(path) as sql_path:
            con = sqlite3.connect(f"{sql_path.resolve().as_uri()}?immutable=1", uri=True)
            try:
                tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                con.close()
        if {"macula", "fits", "renders"} & tables or {"word", "sense", "usual"} <= tables:
            return "linked"
        if {"section", "citation", "work"} <= tables:
            return "philo"
        if {"entry", "reading", "loose_note"} <= tables:
            return "hexapla"
        if {"comment", "edition", "book"} <= tables:
            return "rashi"
        if {"note", "note_verse", "reading_factor"} <= tables:
            return "textual-notes"
        if {"article", "section", "lemma"} <= tables:
            return "field-guide"
        if {"parallel", "difference", "aligned"} <= tables:
            return "parallel-passages"
        if {"verse", "map", "piece"} <= tables:
            return "english"
        if {"rendering", "simplified", "explains"} <= tables:
            return "hebrew-dictionary"
        if {"verses", "lemma", "form"} <= tables:
            return "nt"
        if {"link", "passage", "type"} <= tables:
            return "related-passages"
        if {"link", "reader"} <= tables:
            return "who-is-he"
    return None


@contextmanager
def unpacked_readonly(path, expected_unpacked_sha=None):
    """Yield a readable path for a pack file, decompressing .xz/.gz into a temp dir if needed."""
    path = Path(path)
    if path.suffix not in (".xz", ".gz"):
        yield path
        return
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / path.stem
        data = lzma.decompress(path.read_bytes()) if path.suffix == ".xz" else gzip.decompress(path.read_bytes())
        if expected_unpacked_sha:
            actual = oa.sha256_bytes(data)
            if actual != expected_unpacked_sha:
                raise CompareError(f"unpacked checksum mismatch for {path.name}: expected {expected_unpacked_sha}, got {actual}")
        out.write_bytes(data)
        yield out


def discover_pack_files(packs_dir, manifest_rows):
    """Discover pack files in a directory, preferring unpacked over .xz when both exist."""
    if not packs_dir or not packs_dir.is_dir():
        return []
    by_stem = {}
    for p in sorted(packs_dir.iterdir()):
        if not p.is_file():
            continue
        if p.name.endswith(PACK_SUFFIXES):
            stem = re.sub(r"\.(sqlite(\.xz)?|jsonl(\.gz)?)$", "", p.name)
            # Prefer unpacked (.sqlite / .jsonl) over compressed (.xz / .gz)
            if stem not in by_stem or not p.name.endswith((".xz", ".gz")):
                by_stem[stem] = p
    if by_stem:
        return list(by_stem.values())
    # Fall back to directory-level tables/rows (e.g., models or atlas manifest.tsv)
    if (packs_dir / "manifest.tsv").is_file() or list(packs_dir.glob("*.tsv")) or list(packs_dir.glob("*.jsonl")):
        return [packs_dir]
    return []


def load_records_for_target(desc, root, explicit_reader=None, verify_checksums=True):
    """Load all records for a resolved target.

    Returns dict with keys: records, duplicates, pack_files, reader_names, manifest_rows, notices.
    """
    verified_files, manifest_rows, notices = verify_and_collect_files(desc, verify_checksums=verify_checksums)
    packs_dir = desc["packs_dir"]
    if packs_dir is None:
        # No local packs dir; if release_dir has manifest.tsv for tables (e.g., models-v1 vs models-v2), read tables!
        if desc["release_dir"] and (desc["release_dir"] / "manifest.tsv").is_file():
            cat = (desc["entry"] or {}).get("category")
            if cat in ("models", "maps") or explicit_reader == "tables":
                pack_paths = [desc["release_dir"]]
            else:
                return {
                    "records": {},
                    "duplicates": {},
                    "pack_files": [],
                    "reader_names": [],
                    "manifest_rows": manifest_rows,
                    "notices": notices,
                    "verified_files": verified_files,
                }
        else:
            return {
                "records": {},
                "duplicates": {},
                "pack_files": [],
                "reader_names": [],
                "manifest_rows": manifest_rows,
                "notices": notices,
                "verified_files": verified_files,
            }
    else:
        pack_paths = discover_pack_files(packs_dir, manifest_rows)

    reg_path = root / "integrity/registry.json"
    registry_packs = {}
    if reg_path.is_file():
        import check as integrity_check  # noqa: E402
        registry_packs = integrity_check.Gate(root).packs()

    unpacked_sha_map = {}
    for row in manifest_rows:
        if row.get("file") and row.get("unpacked_sha256"):
            unpacked_sha_map[row["file"]] = row["unpacked_sha256"]
    if desc["entry"] and "files" in desc["entry"]:
        for f in desc["entry"]["files"]:
            if f.get("name") and f.get("unpacked_sha256"):
                unpacked_sha_map[f["name"]] = f["unpacked_sha256"]

    records = {}
    duplicates = {}
    reader_names = set()
    used_packs = []

    for ppath in pack_paths:
        reader_name = infer_reader(ppath, root, explicit_reader=explicit_reader, registry_packs=registry_packs)
        if not reader_name:
            continue
        reader_names.add(reader_name)
        used_packs.append(ppath.name)
        exp_usha = unpacked_sha_map.get(ppath.name) if verify_checksums else None
        with unpacked_readonly(ppath, expected_unpacked_sha=exp_usha) as readable:
            for stream, ident, labels, shown, texts in integrity_readers.records(reader_name, readable):
                key = (stream, str(ident))
                norm_labels = {str(k): str(v) for k, v in (labels or {}).items()}
                norm_texts = {str(k): str(v) for k, v in (texts or {}).items()}
                rec = Record(stream, str(ident), norm_labels, bool(shown), norm_texts, ppath.name)
                if key in duplicates:
                    duplicates[key].append(rec)
                elif key in records:
                    duplicates[key] = [records.pop(key), rec]
                else:
                    records[key] = rec

    return {
        "records": records,
        "duplicates": duplicates,
        "pack_files": sorted(used_packs),
        "reader_names": sorted(reader_names),
        "manifest_rows": manifest_rows,
        "notices": notices,
        "verified_files": verified_files,
    }
