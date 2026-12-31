"""What the catalog tools share: license names, paths, checksums. Standard library only."""
import hashlib
import json
import re
from pathlib import Path

REPOSITORY = "mmccray/open-antiquity"
RELEASE_PREFIX = "https://github.com/%s/releases/download/" % REPOSITORY
RELEASE_PAGE = "https://github.com/%s/releases/tag/" % REPOSITORY
MAX_FILE_SIZE = 50 * 1000 * 1000  # a file must be smaller than this
CATALOG_SCHEMA = 1
METADATA_FILES = ("ATTRIBUTION.md", "LICENSES.txt", "manifest.json", "manifest.tsv")
NOTICES = ("ATTRIBUTION.md", "LICENSES.txt")

CATEGORIES = ("text", "commentary", "dictionary", "alignment", "models", "maps")
LINK_METHODS = ("published", "automatic", "ai", "human", "unstated")

# Labels the published manifests use, and the catalog's name for each.
LICENSE_LABELS = {
    "public domain": "Public-Domain",
    "cc0": "CC0-1.0",
    "cc0 1.0": "CC0-1.0",
    "odbl 1.0": "ODbL-1.0",  # restricted; here so that old releases can be named
}
OPEN_LICENSE = re.compile(r"^(Public-Domain|CC0-1\.0|CC-BY(-SA)?-(1\.0|2\.0|2\.5|3\.0|4\.0))$")
_CC_LABEL = re.compile(r"^cc[ -]by([ -]sa)?[ -](1\.0|2\.0|2\.5|3\.0|4\.0)$", re.I)
_RESTRICTED = re.compile(
    r"\bN[CD]\b|non-?commercial|no-?deriv|odbl|open database|gpl|all rights reserved|proprietary"
    r"|permission|unlicensed|copyright", re.I)


def license_id(label):
    """The catalog's name for one license label. An unknown label comes back as it is."""
    text = " ".join(str(label or "").split())
    known = LICENSE_LABELS.get(text.lower())
    if known:
        return known
    m = _CC_LABEL.match(text)
    if m:
        return "CC-BY%s-%s" % ("-SA" if m.group(1) else "", m.group(2))
    return text


def license_ids(label):
    """Every license in a pack's label, such as "Public domain; tags CC BY 4.0"."""
    out = []
    for piece in str(label or "").split(";"):
        piece = re.sub(r"^\s*(text|tags)\b:?\s*", "", piece)
        name = license_id(piece)
        if name not in out:
            out.append(name)
    return out


def license_problem(name):
    """None for an open license, else "restricted" or "unknown"."""
    if isinstance(name, str) and OPEN_LICENSE.match(name):
        return None
    return "restricted" if _RESTRICTED.search(str(name or "")) else "unknown"


def is_share_alike(name):
    return str(name).startswith("CC-BY-SA-")


def safe_name(name):
    """A plain file name: no folder, no hidden file, nothing that could leave the target folder."""
    return isinstance(name, str) and bool(re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", name))


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def dump_json(value):
    return json.dumps(value, ensure_ascii=False, indent=1) + "\n"
