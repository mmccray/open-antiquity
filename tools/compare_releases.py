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
            if Path(readable).is_dir() and reader_name not in ("tables", "rows"):
                raise CompareError(f"reader {reader_name!r} expects a pack file, not directory {readable}")
            for stream, ident, labels, shown, texts in integrity_readers.records(reader_name, readable):
                key = (stream, str(ident))
                norm_labels = {str(k): str(v) for k, v in (labels or {}).items()}
                norm_texts = {str(k): str(v) for k, v in (texts or {}).items()}
                rec = Record(stream, str(ident), norm_labels, bool(shown), norm_texts, ppath.name)
                if key in duplicates:
                    duplicates[key].append(rec)
                elif key in records:
                    prev = records[key]
                    # Across different split packs, identical shared metadata/source records are not ambiguous.
                    if prev.pack != rec.pack and (prev.labels, prev.shown, prev.texts) == (rec.labels, rec.shown, rec.texts):
                        continue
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


def _preview(text, limit=TEXT_PREVIEW_LEN):
    s = " ".join(str(text or "").split())
    if len(s) <= limit:
        return s
    return s[: limit - 3] + "..."


def _summarize_record(rec):
    return {
        "stream": rec.stream,
        "id": rec.ident,
        "pack": rec.pack,
        "shown": rec.shown,
        "labels": dict(sorted(rec.labels.items())),
        "texts": {k: _preview(v) for k, v in sorted(rec.texts.items())},
    }


def _diff_dicts(old_d, new_d):
    changed = {}
    for k in sorted(set(old_d) | set(new_d)):
        ov = old_d.get(k)
        nv = new_d.get(k)
        if ov != nv:
            changed[k] = {"old": ov, "new": nv}
    return changed


def _is_speaker_record(rec):
    if rec.stream in ("tag", "tagged") and (
        rec.labels.get("kind") == "speaker"
        or str(rec.labels.get("tag", "")).startswith("speaker:")
        or ":speaker:" in rec.ident
        or rec.ident.startswith("speaker:")
    ):
        return True
    if rec.stream in ("link", "on-the-page") and any(k in rec.labels for k in ("on", "to")):
        return True
    return False


def classify_change(old_rec, new_rec):
    """Return sorted list of change categories between two versions of the same (stream, id)."""
    cats = []
    text_diff = _diff_dicts(old_rec.texts, new_rec.texts)
    label_diff = _diff_dicts(old_rec.labels, new_rec.labels)

    if text_diff:
        cats.append("text_changed")
    if label_diff:
        cats.append("label_changed")

    changed_label_keys = set(label_diff)
    changed_text_keys = set(text_diff)

    if (changed_label_keys & SPEAKER_KEYS) or (
        (label_diff or text_diff) and (_is_speaker_record(old_rec) or _is_speaker_record(new_rec))
    ):
        cats.append("speaker_changed")

    if old_rec.shown != new_rec.shown:
        cats.append("visibility_changed")

    if (changed_label_keys & UNCERTAINTY_KEYS) or new_rec.stream == "doubtful" or old_rec.stream == "doubtful":
        if label_diff or text_diff:
            cats.append("uncertainty_changed")

    if changed_label_keys & REVIEW_KEYS:
        cats.append("review_changed")

    if (
        (changed_label_keys & LICENSE_SOURCE_KEYS)
        or (changed_text_keys & LICENSE_SOURCE_KEYS)
        or old_rec.stream in ("source", "about")
        or new_rec.stream in ("source", "about")
    ):
        cats.append("license_attribution_source_changed")

    return sorted(set(cats))


def needs_review_reasons(rec):
    """Return list of reasons a record needs human review, or empty list."""
    reasons = []
    if not rec.shown:
        reasons.append("hidden")
    if rec.stream == "doubtful":
        reasons.append("doubtful-stream")
    for k in sorted(UNCERTAINTY_KEYS & set(rec.labels)):
        val = rec.labels[k].strip().lower()
        if val in UNCERTAIN_VALUES:
            reasons.append(f"{k}:{val}")
    method = rec.labels.get("method", "").strip().lower()
    if method in AI_UNSTATED_METHODS:
        reasons.append(f"method:{method}")
    reviewed = rec.labels.get("reviewed", "").strip().lower()
    if reviewed in ("0", "false", "no"):
        reasons.append("unreviewed")
    return reasons


def diff_catalog_and_manifests(old_desc, new_desc, old_data, new_data):
    """Compare catalog entries, manifest rows, and notices."""
    oe = old_desc.get("entry") or {}
    ne = new_desc.get("entry") or {}

    def _sources_map(entry):
        return {s["id"]: s for s in entry.get("sources") or [] if isinstance(s, dict) and "id" in s}

    osrc = _sources_map(oe)
    nsrc = _sources_map(ne)
    sources_added = sorted(set(nsrc) - set(osrc))
    sources_removed = sorted(set(osrc) - set(nsrc))
    sources_changed = []
    for sid in sorted(set(osrc) & set(nsrc)):
        diffs = {}
        for field in ("license", "version", "url", "credit", "title", "by"):
            if osrc[sid].get(field) != nsrc[sid].get(field):
                diffs[field] = {"old": osrc[sid].get(field), "new": nsrc[sid].get(field)}
        if diffs:
            sources_changed.append({"id": sid, "changes": diffs})

    def _files_map(rows):
        out = {}
        for r in rows:
            key = r.get("file") or r.get("slug") or r.get("id") or ""
            if key:
                out[key] = r
        return out

    om = _files_map(old_data.get("manifest_rows") or [])
    nm = _files_map(new_data.get("manifest_rows") or [])
    files_added = sorted(set(nm) - set(om))
    files_removed = sorted(set(om) - set(nm))
    files_changed = []
    for fn in sorted(set(om) & set(nm)):
        diffs = {}
        for field in ("sha256", "size", "unpacked_sha256", "license", "author", "url"):
            if om[fn].get(field) != nm[fn].get(field):
                diffs[field] = {"old": om[fn].get(field), "new": nm[fn].get(field)}
        if diffs:
            files_changed.append({"file": fn, "changes": diffs})

    notice_diffs = _diff_dicts(old_data.get("notices") or {}, new_data.get("notices") or {})

    return {
        "old_id": old_desc["target"],
        "new_id": new_desc["target"],
        "old_release": old_desc.get("release"),
        "new_release": new_desc.get("release"),
        "licenses": {
            "old": oe.get("licenses"),
            "new": ne.get("licenses"),
            "changed": bool(oe and ne and oe.get("licenses") != ne.get("licenses")),
            "old_published_license": oe.get("published_license"),
            "new_published_license": ne.get("published_license"),
            "old_status": oe.get("license_status"),
            "new_status": ne.get("license_status"),
            "old_note": oe.get("license_note"),
            "new_note": ne.get("license_note"),
        },
        "attribution": {
            "old": oe.get("attribution"),
            "new": ne.get("attribution"),
            "changed": bool(oe and ne and oe.get("attribution") != ne.get("attribution")),
        },
        "links": {
            "old": oe.get("links"),
            "new": ne.get("links"),
            "changed": bool(oe and ne and oe.get("links") != ne.get("links")),
        },
        "sources": {
            "added": sources_added,
            "removed": sources_removed,
            "changed": sources_changed,
        },
        "manifest_files": {
            "added": files_added,
            "removed": files_removed,
            "changed": files_changed,
        },
        "notices": notice_diffs,
    }


def diff_records(old_data, new_data):
    """Compare all records between old_data and new_data deterministically."""
    old_recs = old_data["records"]
    new_recs = new_data["records"]
    old_dups = old_data["duplicates"]
    new_dups = new_data["duplicates"]

    ambiguous_keys = sorted(set(old_dups) | set(new_dups))
    ambiguous_items = []
    for key in ambiguous_keys:
        ambiguous_items.append({
            "stream": key[0],
            "id": key[1],
            "old_count": len(old_dups.get(key, [])) or (1 if key in old_recs else 0),
            "new_count": len(new_dups.get(key, [])) or (1 if key in new_recs else 0),
        })

    skip = set(ambiguous_keys)
    all_keys = sorted((set(old_recs) | set(new_recs)) - skip)

    added = []
    removed = []
    modified_by_cat = {
        "text_changed": [],
        "label_changed": [],
        "speaker_changed": [],
        "visibility_changed": [],
        "uncertainty_changed": [],
        "review_changed": [],
        "license_attribution_source_changed": [],
    }
    newly_hidden = []
    newly_shown = []
    added_hidden = []
    unchanged_count = 0
    modified_count = 0
    per_stream = {}

    def _stream_bucket(stream):
        return per_stream.setdefault(stream, {
            "old": 0, "new": 0, "added": 0, "removed": 0, "modified": 0, "unchanged": 0, "needs_review": 0,
        })

    for key in all_keys:
        o = old_recs.get(key)
        n = new_recs.get(key)
        sb = _stream_bucket(key[0])
        if o is not None:
            sb["old"] += 1
        if n is not None:
            sb["new"] += 1

        if o is None:
            item = _summarize_record(n)
            added.append(item)
            sb["added"] += 1
            if not n.shown:
                added_hidden.append(item)
        elif n is None:
            item = _summarize_record(o)
            removed.append(item)
            sb["removed"] += 1
        else:
            cats = classify_change(o, n)
            if not cats:
                unchanged_count += 1
                sb["unchanged"] += 1
            else:
                modified_count += 1
                sb["modified"] += 1
                entry = {
                    "stream": key[0],
                    "id": key[1],
                    "categories": cats,
                    "old_pack": o.pack,
                    "new_pack": n.pack,
                    "shown": {"old": o.shown, "new": n.shown},
                    "label_diff": _diff_dicts(o.labels, n.labels),
                    "text_diff": {
                        k: {"old": _preview(v["old"]), "new": _preview(v["new"])}
                        for k, v in _diff_dicts(o.texts, n.texts).items()
                    },
                }
                for c in cats:
                    modified_by_cat[c].append(entry)
                if o.shown and not n.shown:
                    newly_hidden.append(entry)
                elif not o.shown and n.shown:
                    newly_shown.append(entry)

    # Always report records in new that need human review
    needs_review = []
    needs_review_by_reason = collections.Counter()
    for key in sorted(new_recs):
        if key in skip:
            continue
        rec = new_recs[key]
        reasons = needs_review_reasons(rec)
        if reasons:
            _stream_bucket(rec.stream)["needs_review"] += 1
            for r in reasons:
                needs_review_by_reason[r] += 1
            item = _summarize_record(rec)
            item["reasons"] = reasons
            needs_review.append(item)

    counts = {
        "old_total": sum(1 for _ in old_recs) + sum(len(v) for v in old_dups.values()),
        "new_total": sum(1 for _ in new_recs) + sum(len(v) for v in new_dups.values()),
        "unchanged": unchanged_count,
        "added": len(added),
        "removed": len(removed),
        "modified": modified_count,
        "ambiguous_duplicates": len(ambiguous_items),
        "text_changed": len(modified_by_cat["text_changed"]),
        "label_changed": len(modified_by_cat["label_changed"]),
        "speaker_changed": len(modified_by_cat["speaker_changed"]),
        "visibility_changed": len(modified_by_cat["visibility_changed"]),
        "newly_hidden": len(newly_hidden),
        "newly_shown": len(newly_shown),
        "added_hidden": len(added_hidden),
        "uncertainty_changed": len(modified_by_cat["uncertainty_changed"]),
        "review_changed": len(modified_by_cat["review_changed"]),
        "license_attribution_source_changed": len(modified_by_cat["license_attribution_source_changed"]),
        "needs_review": len(needs_review),
    }

    return {
        "counts": counts,
        "per_stream": dict(sorted(per_stream.items())),
        "needs_review_by_reason": dict(sorted(needs_review_by_reason.items())),
        "items": {
            "added": added,
            "removed": removed,
            "ambiguous_duplicate": ambiguous_items,
            "newly_hidden": newly_hidden,
            "newly_shown": newly_shown,
            "added_hidden": added_hidden,
            "needs_review": needs_review,
            **modified_by_cat,
        },
    }


def evaluate_integrity_flags(catalog_diff, record_diff):
    """Evaluate open-antiquity integrity and policy rules; return list of failure flags."""
    flags = []
    counts = record_diff["counts"]
    items = record_diff["items"]

    if counts["removed"] > 0:
        flags.append({
            "code": "unexplained-drop",
            "severity": "error",
            "count": counts["removed"],
            "message": f"{counts['removed']} record(s) removed between old and new versions",
            "sample_ids": [f"{x['stream']}:{x['id']}" for x in items["removed"][:5]],
        })

    hidden_count = counts["newly_hidden"] + counts["added_hidden"]
    if hidden_count > 0:
        sample = [f"{x['stream']}:{x['id']}" for x in (items["newly_hidden"] + items["added_hidden"])[:5]]
        flags.append({
            "code": "hidden-record",
            "severity": "error",
            "count": hidden_count,
            "message": f"{hidden_count} record(s) hidden or added as hidden (newly_hidden={counts['newly_hidden']}, added_hidden={counts['added_hidden']})",
            "sample_ids": sample,
        })

    if counts["label_changed"] > 0 or counts["speaker_changed"] > 0:
        sample = [f"{x['stream']}:{x['id']}" for x in (items["speaker_changed"] or items["label_changed"])[:5]]
        flags.append({
            "code": "relabeling",
            "severity": "error",
            "count": counts["label_changed"],
            "message": f"{counts['label_changed']} record(s) relabeled (speaker_changed={counts['speaker_changed']})",
            "sample_ids": sample,
        })

    lic_reasons = []
    if catalog_diff["licenses"]["changed"]:
        lic_reasons.append(f"dataset licenses {catalog_diff['licenses']['old']} -> {catalog_diff['licenses']['new']}")
    if catalog_diff["attribution"]["changed"]:
        lic_reasons.append("dataset attribution changed")
    if catalog_diff["sources"]["removed"]:
        lic_reasons.append(f"sources removed: {', '.join(catalog_diff['sources']['removed'])}")
    for sc in catalog_diff["sources"]["changed"]:
        if "license" in sc["changes"] or "credit" in sc["changes"]:
            lic_reasons.append(f"source {sc['id']} license/credit changed")
    for fc in catalog_diff["manifest_files"]["changed"]:
        if "license" in fc["changes"]:
            lic_reasons.append(f"manifest file {fc['file']} license changed")
    if counts["license_attribution_source_changed"] > 0:
        lic_reasons.append(f"{counts['license_attribution_source_changed']} record(s) changed license/attribution/source")
    if lic_reasons:
        flags.append({
            "code": "license-change",
            "severity": "error",
            "count": max(1, counts["license_attribution_source_changed"]),
            "message": "; ".join(lic_reasons),
            "sample_ids": [f"{x['stream']}:{x['id']}" for x in items["license_attribution_source_changed"][:5]],
        })

    if counts["ambiguous_duplicates"] > 0:
        flags.append({
            "code": "ambiguous-duplicate",
            "severity": "error",
            "count": counts["ambiguous_duplicates"],
            "message": f"{counts['ambiguous_duplicates']} ambiguous duplicate identifier(s) found",
            "sample_ids": [f"{x['stream']}:{x['id']}" for x in items["ambiguous_duplicate"][:5]],
        })

    return flags


def stratified_sample(record_diff, seed=DEFAULT_SEED, max_total=DEFAULT_SAMPLE_SIZE):
    """Build a bounded, reproducible stratified sample across change/review categories and streams."""
    rng = random.Random(seed)
    strata_order = (
        "ambiguous_duplicate",
        "removed",
        "speaker_changed",
        "visibility_changed",
        "license_attribution_source_changed",
        "uncertainty_changed",
        "review_changed",
        "label_changed",
        "text_changed",
        "added",
        "needs_review",
    )
    items_map = record_diff["items"]
    non_empty = [s for s in strata_order if items_map.get(s)]
    if not non_empty or max_total <= 0:
        return {"seed": seed, "max_total": max_total, "sampled_count": 0, "strata": {}, "items": []}

    per_stratum_base = max(1, max_total // len(non_empty))
    remainder = max(0, max_total - per_stratum_base * len(non_empty))

    sampled = []
    strata_counts = {}
    for idx, stratum in enumerate(non_empty):
        quota = per_stratum_base + (1 if idx < remainder else 0)
        if len(sampled) >= max_total:
            break
        quota = min(quota, max_total - len(sampled))
        pool = list(items_map[stratum])
        by_stream = collections.defaultdict(list)
        for item in pool:
            by_stream[item["stream"]].append(item)

        chosen = []
        streams = sorted(by_stream)
        for st in streams:
            rng.shuffle(by_stream[st])

        # Round-robin across streams so smaller streams are represented
        while len(chosen) < quota and any(by_stream[st] for st in streams):
            for st in streams:
                if by_stream[st] and len(chosen) < quota:
                    chosen.append(by_stream[st].pop())

        strata_counts[stratum] = len(chosen)
        for item in chosen:
            sampled.append({"stratum": stratum, **item})

    return {
        "seed": seed,
        "max_total": max_total,
        "sampled_count": len(sampled),
        "strata": strata_counts,
        "items": sampled,
    }


def build_report(
    old_target,
    new_target,
    catalog_path=None,
    old_packs=None,
    new_packs=None,
    reader=None,
    verify_checksums=True,
    seed=DEFAULT_SEED,
    sample_size=DEFAULT_SAMPLE_SIZE,
    root=ROOT,
):
    """Run the full offline comparison and return the deterministic report dict."""
    cat_path = Path(catalog_path) if catalog_path else Path(root) / "catalog/catalog.json"
    catalog = load_catalog(cat_path)

    old_desc = resolve_target(old_target, old_packs, catalog, Path(root), "old")
    new_desc = resolve_target(new_target, new_packs, catalog, Path(root), "new")

    old_data = load_records_for_target(old_desc, Path(root), explicit_reader=reader, verify_checksums=verify_checksums)
    new_data = load_records_for_target(new_desc, Path(root), explicit_reader=reader, verify_checksums=verify_checksums)

    catalog_diff = diff_catalog_and_manifests(old_desc, new_desc, old_data, new_data)
    record_diff = diff_records(old_data, new_data)
    flags = evaluate_integrity_flags(catalog_diff, record_diff)
    sample = stratified_sample(record_diff, seed=seed, max_total=sample_size)

    return {
        "schema": 1,
        "old": {
            "target": old_target,
            "release": old_desc.get("release"),
            "packs_dir": str(old_desc["packs_dir"]) if old_desc.get("packs_dir") else None,
            "readers": old_data["reader_names"],
            "pack_files": old_data["pack_files"],
            "verified_files": old_data["verified_files"],
        },
        "new": {
            "target": new_target,
            "release": new_desc.get("release"),
            "packs_dir": str(new_desc["packs_dir"]) if new_desc.get("packs_dir") else None,
            "readers": new_data["reader_names"],
            "pack_files": new_data["pack_files"],
            "verified_files": new_data["verified_files"],
        },
        "status": "fail" if flags else "pass",
        "integrity_flags": flags,
        "catalog_diff": catalog_diff,
        "counts": record_diff["counts"],
        "per_stream": record_diff["per_stream"],
        "needs_review_by_reason": record_diff["needs_review_by_reason"],
        "needs_review": record_diff["items"]["needs_review"][:200],
        "ambiguous_duplicates": record_diff["items"]["ambiguous_duplicate"],
        "sample": sample,
    }


def render_markdown(report):
    """Render a short, readable Markdown review report."""
    lines = [
        f"# Release Comparison: `{report['old']['target']}` -> `{report['new']['target']}`",
        "",
        f"- **Status:** `{report['status'].upper()}` ({len(report['integrity_flags'])} integrity flag(s))",
        f"- **Old release:** `{report['old']['release']}` (packs: {len(report['old']['pack_files'])}, readers: {', '.join(report['old']['readers']) or 'none'})",
        f"- **New release:** `{report['new']['release']}` (packs: {len(report['new']['pack_files'])}, readers: {', '.join(report['new']['readers']) or 'none'})",
        f"- **Sample:** {report['sample']['sampled_count']} item(s) (seed `{report['sample']['seed']}`, max {report['sample']['max_total']})",
        "",
        "## Integrity Flags",
        "",
    ]
    if not report["integrity_flags"]:
        lines.append("None.")
    else:
        for f in report["integrity_flags"]:
            lines.append(f"- **`{f['code']}`** ({f['severity']}, count={f['count']}): {f['message']}")
            if f.get("sample_ids"):
                lines.append(f"  - Examples: {', '.join(f'`{x}`' for x in f['sample_ids'])}")

    cd = report["catalog_diff"]
    lines += [
        "",
        "## Catalog, License, and Source Changes",
        "",
        f"- **Licenses:** `{cd['licenses']['old']}` -> `{cd['licenses']['new']}` (changed: {cd['licenses']['changed']})",
        f"- **Attribution changed:** {cd['attribution']['changed']}",
        f"- **Links metadata changed:** {cd['links']['changed']}",
        f"- **Sources:** +{len(cd['sources']['added'])} / -{len(cd['sources']['removed'])} / ~{len(cd['sources']['changed'])}",
        f"- **Manifest files:** +{len(cd['manifest_files']['added'])} / -{len(cd['manifest_files']['removed'])} / ~{len(cd['manifest_files']['changed'])}",
        f"- **Notice file diffs:** {', '.join(sorted(cd['notices'])) or 'none'}",
        "",
        "## Record Counts",
        "",
        "| Category | Count |",
        "|---|---:|",
    ]
    for k, v in report["counts"].items():
        lines.append(f"| `{k}` | {v} |")

    if report["per_stream"]:
        lines += [
            "",
            "## Per-Stream Breakdown",
            "",
            "| Stream | Old | New | Added | Removed | Modified | Unchanged | Needs Review |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for st, sb in report["per_stream"].items():
            lines.append(
                f"| `{st}` | {sb['old']} | {sb['new']} | {sb['added']} | {sb['removed']} | {sb['modified']} | {sb['unchanged']} | {sb['needs_review']} |"
            )

    if report["needs_review_by_reason"]:
        lines += [
            "",
            "## Records Needing Review",
            "",
            "| Reason | Count |",
            "|---|---:|",
        ]
        for reason, cnt in report["needs_review_by_reason"].items():
            lines.append(f"| `{reason}` | {cnt} |")

    lines += [
        "",
        f"## Stratified Sample (seed `{report['sample']['seed']}`)",
        "",
    ]
    if not report["sample"]["items"]:
        lines.append("No changed, duplicate, or review-flagged records to sample.")
    else:
        for item in report["sample"]["items"]:
            stratum = item["stratum"]
            ident = f"{item['stream']}:{item['id']}"
            if stratum == "ambiguous_duplicate":
                lines.append(f"- **[{stratum}]** `{ident}` (old_count={item['old_count']}, new_count={item['new_count']})")
            elif "categories" in item:
                cats = ", ".join(item["categories"])
                lines.append(f"- **[{stratum}]** `{ident}` ({cats})")
            elif "reasons" in item:
                reasons = ", ".join(item["reasons"])
                lines.append(f"- **[{stratum}]** `{ident}` (reasons: {reasons})")
            else:
                lines.append(f"- **[{stratum}]** `{ident}` (pack: `{item.get('pack', '')}`)")
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("old", help="old dataset ID, release tag, or pack directory")
    p.add_argument("new", help="new dataset ID, release tag, or pack directory")
    p.add_argument("--catalog", type=Path, default=ROOT / "catalog/catalog.json", help="path to catalog.json")
    p.add_argument("--old-packs", type=Path, help="directory containing old pack files")
    p.add_argument("--new-packs", type=Path, help="directory containing new pack files")
    p.add_argument("--reader", help="override integrity reader name")
    p.add_argument("--skip-checksums", action="store_true", help="skip checksum verification against manifest/catalog")
    p.add_argument("--seed", type=int, default=DEFAULT_SEED, help="PRNG seed for stratified sampling")
    p.add_argument("--sample-size", type=int, default=DEFAULT_SAMPLE_SIZE, help="max stratified sample size")
    p.add_argument("--json-out", type=Path, help="write deterministic JSON report to this path")
    p.add_argument("--md-out", type=Path, help="write Markdown report to this path")
    p.add_argument("--no-fail-on-flags", action="store_true", help="exit 0 even when integrity flags are raised")
    args = p.parse_args(argv)

    try:
        report = build_report(
            args.old,
            args.new,
            catalog_path=args.catalog,
            old_packs=args.old_packs,
            new_packs=args.new_packs,
            reader=args.reader,
            verify_checksums=not args.skip_checksums,
            seed=args.seed,
            sample_size=args.sample_size,
            root=ROOT,
        )
    except CompareError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    md_text = render_markdown(report)
    json_text = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json_text, encoding="utf-8")
    if args.md_out:
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        args.md_out.write_text(md_text, encoding="utf-8")

    if not args.json_out and not args.md_out:
        print(md_text, end="")
    elif not args.md_out:
        print(md_text, end="")

    if report["integrity_flags"] and not args.no_fail_on_flags:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
