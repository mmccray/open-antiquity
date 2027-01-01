"""Compare every license label with the license recorded for it. Used by validate_catalog.py; no network.

catalog/licenses.json is the record, written by hand from what the sources themselves say. Release manifests,
release descriptions, the catalog and the channels must agree with it and give the credits it asks for.
"""
import csv
import io

import oalib as oa

# Published releases that break the rule for public data (PD, CC0, CC BY, CC BY-SA). Each exception is tied to the
# checksum of one published file, so that nothing new can use it. Never add a new release.
LEGACY_RESTRICTED = {
    # The first map. atlas-levant-v2 replaced it; it stays online for older apps.
    ("atlas-levant-v1", "levant.zip", "8f4c0952b111034bef49dbbad136dece9e65c2cb92e615861e92d5e14c281e24"):
        {"ODbL-1.0", "LicenseRef-Copernicus-DEM"},
}
# Published before a source of theirs was found to be in doubt. This does not clear them: REVIEW.md must name them.
LEGACY_UNCLEAR = {
    ("linked-v1", "manifest.tsv", "8ac467106ccbb68e6b734bdeff45f6ac503342cbe5179720896638e270c2473f"),
    ("linked-v2", "manifest.tsv", "72934fe83328a5f289148dfdddd6497652f1d46a481c4e80d9938c227f189f14"),
    # Reviewed lxx-morph release under Mason's standing exception (Jan 1, 2027); license remains unclear and is noted in REVIEW.md.
    ("hebrew-dictionary-septuagint-v1", "manifest.tsv", "4c88ee3caad9651b5177776b35b58649ccb1717465f313dd6df27591d96052d6"),
}


def squeeze(text):
    return " ".join(str(text or "").split()).lower()


def allowed_restricted(release):
    out = set()
    for (tag, name, sha), names in LEGACY_RESTRICTED.items():
        if tag == release["tag"] and any(a["name"] == name and a["sha256"] == sha for a in release["assets"]):
            out |= names
    return out


def may_be_unclear(release):
    return any(tag == release["tag"] and any(a["name"] == name and a["sha256"] == sha for a in release["assets"])
               for tag, name, sha in LEGACY_UNCLEAR)


def check(root, record, lock, described, catalog, report):
    """record: catalog/licenses.json; lock: tag -> release; described: datasets.json; catalog: catalog.json."""
    sources, releases = record.get("sources", {}), record.get("releases", {})
    for tag in sorted(set(releases) - set(lock)):
        report("license-unrecorded", tag, "catalog/licenses.json records a release nobody published")
    review = root / "REVIEW.md"
    review = review.read_text(encoding="utf-8") if review.exists() else ""
    entries = {}
    for d in catalog.get("datasets", []):
        entries.setdefault(d.get("release"), []).append(d)
    for e in described.get("excluded", []):
        entries.setdefault(e.get("release"), []).append(e)

    totals = {}  # tag -> (every license of the release, whether a source of it is unclear)
    for tag, release in sorted(lock.items()):
        if tag not in releases:
            report("license-unrecorded", tag, "no license is recorded for this release in catalog/licenses.json")
            continue
        rec = releases[tag]
        legacy = allowed_restricted(release)

        def label(name, where):
            problem = None if name in legacy else oa.license_problem(name)
            if problem:
                report("license-" + problem, where, "%r is not for public data, and no legacy exception covers it" % name)

        rows = manifest_rows(root, tag)
        files = {name: file_licenses(record, rec, row, "%s/%s" % (tag, name), report) for name, row in rows.items()}
        whole = sorted({x for names in files.values() for x in names})
        for name in whole:
            label(name, tag)

        # The manifest's own labels, right or known to be wrong
        embedded = rec.get("embedded_label")
        stale = []
        for name, row in sorted(rows.items()):
            if sorted(oa.license_ids(row.get("license"))) == files[name]:
                continue
            if row.get("license") == embedded and rec.get("correction"):
                stale.append(name)
            else:
                report("license-mismatch", "%s/%s" % (tag, name),
                       "the manifest says %r, the record %s" % (row.get("license"), ", ".join(files[name]) or "nothing"))
        if embedded and not stale:
            report("license-mismatch", tag, "the record speaks of a wrong label %r that the manifest does not have" % embedded)

        # What the release page and the catalog say
        description = squeeze(release.get("description"))
        for text in rec.get("correction", []) + rec.get("description_must_say", []):
            if squeeze(text) not in description:
                report("license-uncorrected", tag, "the release description does not say: " + text)
        notices = description + " " + " ".join(
            squeeze(p.read_text(encoding="utf-8")) for p in (root / "catalog/releases" / tag / n for n in oa.METADATA_FILES) if p.exists())

        used = set()
        for d in entries.get(tag, []):
            where = d.get("id") or tag
            named = [f.get("name") for f in d.get("files", [])] or list(files)
            expected = sorted({x for n in named for x in files.get(n, [])})
            if sorted(d.get("licenses") or []) != expected:
                report("license-mismatch", where, "the catalog says %s, the record %s" % (
                    ", ".join(d.get("licenses") or []) or "nothing", ", ".join(expected)))
            for f in d.get("files", []):
                if sorted(f.get("licenses") or []) != files.get(f.get("name"), []):
                    report("license-mismatch", "%s/%s" % (where, f.get("name")), "the catalog's license is not the recorded one")
            if embedded and not d.get("license_note"):
                report("license-uncorrected", where, "the catalog needs a license_note about the wrong label in the release")
            said = squeeze(oa.dump_json({k: v for k, v in d.items() if k != "files"}))
            for s in d.get("sources") or []:
                known = sources.get(s.get("id"))
                at = "%s, source %s" % (where, s.get("id"))
                if known is None:
                    report("license-unrecorded", at, "no license is recorded for this source in catalog/licenses.json")
                    continue
                used.add(s["id"])
                if s.get("license") != known.get("license"):
                    report("license-mismatch", at, "the catalog says %s, the record %s" % (s.get("license"), known.get("license")))
                if not known.get("evidence") or not known.get("checked"):
                    report("license-unrecorded", at, "the record needs evidence and the date it was checked")
                label(known.get("license"), at)
                if known.get("license") == "ODbL-1.0" and "ODbL-1.0" not in expected:
                    report("license-mismatch", at, "made with ODbL data, so the release is under ODbL too")
                for credit in known.get("credit", []):
                    if squeeze(credit) not in said:
                        report("credit-missing", at, "the catalog does not give the credit: " + credit)
                    if squeeze(credit) not in notices:
                        report("credit-missing", at, "neither the release's files nor its description give the credit: " + credit)
            for i in rec.get("sources", []):
                if i not in {s.get("id") for s in d.get("sources") or []}:
                    report("credit-missing", where, "the catalog leaves out the source " + i)

            doubtful = sorted(s.get("id") for s in d.get("sources") or [] if sources.get(s.get("id"), {}).get("status") == "unclear")
            if doubtful:
                if not may_be_unclear(release):
                    report("license-unclear", where, "its source %s has an unclear license; such data may not be published" % ", ".join(doubtful))
                if d.get("license_status") != "unclear" or not d.get("license_note"):
                    report("license-unclear", where, "the catalog must say license_status unclear, with a license_note")
                if "`%s`" % tag not in review:
                    report("license-unclear", where, "REVIEW.md does not name `%s`" % tag)
            elif d.get("license_status"):
                report("license-unclear", where, "license_status without an unclear source in the record")
        doubt = any(sources[i].get("status") == "unclear" for i in used)
        totals[tag] = whole, doubt

    check_channels(root, totals, review, report)


def manifest_rows(root, tag):
    path = root / "catalog/releases" / tag / "manifest.tsv"
    if not path.exists():
        return {}  # the validator reports it
    table = csv.DictReader(io.StringIO(path.read_text(encoding="utf-8")), delimiter="\t", quoting=csv.QUOTE_NONE)
    return {row.get("file"): row for row in table}


def file_licenses(record, rec, row, where, report):
    """The recorded licenses of one file: by name, or for a model by the works it was made from."""
    if "files" in rec:
        names = rec["files"].get(row.get("file"), rec["files"].get("*"))
        if names is None:
            report("license-unrecorded", where, "no license is recorded for this file")
        return sorted(names or [])
    works, makers = record.get("works", {}), [a.split(" / ")[0].strip() for a in str(row.get("author") or "").split(",")]
    urls = str(row.get("source_url") or "").split()
    found = []
    for url in urls:
        if url not in works:
            report("license-unrecorded", where, "no license is recorded for " + url)
            continue
        found.append(works[url]["license"])
        if works[url]["by"] not in makers:
            report("credit-missing", where, "%s made %s and is not credited" % (works[url]["by"], url))
    own = [m for m in makers if m in record.get("originals", {})]
    found += [record["originals"][m] for m in own]
    if not urls and (not own or own != makers):
        report("license-unrecorded", where, "neither a recorded work nor by a recorded maker: %s" % row.get("author"))
    return sorted(set(found))


def check_channels(root, totals, review, report):
    for path in sorted((root / "channels").glob("*.json")):
        try:
            c = oa.read_json(path)
            tag = str(c["base_url"]).rsplit("/", 1)[-1]
        except (ValueError, KeyError, TypeError):
            continue  # the validator reports it
        if tag not in totals:
            continue  # so too a release that is not there, or not recorded
        where = path.relative_to(root)
        licenses, doubt = totals[tag]
        if sorted(c.get("licenses") or []) != licenses:
            report("license-mismatch", where, "the channel says %s, the record of %s %s" % (
                ", ".join(c.get("licenses") or []) or "nothing", tag, ", ".join(licenses)))
        for name in licenses:
            if oa.license_problem(name):
                report("license-restricted", where, "a channel may not point at %s data" % name)
        if doubt and (c.get("license_status") != "unclear" or not c.get("license_note")):
            report("license-unclear", where, "%s has an unclear source; say license_status unclear, with a license_note" % tag)
        if doubt and "`%s`" % where.as_posix() not in review:
            report("license-unclear", where, "REVIEW.md does not name `%s`" % where.as_posix())
        if not doubt and c.get("license_status"):
            report("license-unclear", where, "license_status without an unclear source in the record")
