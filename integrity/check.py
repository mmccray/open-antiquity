#!/usr/bin/env python3
"""The data integrity check: whether every pack holds what its sources say. README.md explains it.

  python3 integrity/check.py                   what CI runs: a few seconds, no network, no model
  python3 integrity/check.py --packs FOLDER    also reads the packs in FOLDER, record by record (NAME.sqlite, NAME.sqlite.xz, NAME.zip of maps)
  python3 integrity/check.py --record FOLDER   the same, and writes built/ for the packs that are what they should be

Nothing here writes the expectations. derive.py does, when a person runs it with the sources."""
import argparse
import csv
import fnmatch
import gzip
import importlib
import lzma
import re
import sys
import tempfile
import zipfile
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate  # noqa: E402
import readers  # noqa: E402
from gate import Broken, sha256  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
HOW = "see integrity/README.md, \"A new pack\""


class Gate:
    """The committed files of the gate, and the repository they are about."""

    def __init__(self, root=ROOT):
        self.root = Path(root)
        self.here = self.root / "integrity"
        self.registry = gate.read(self.here / "registry.json")
        self.allowlist = gate.read(self.here / "allowlist.json")
        self.notices = []
        # What one repository has and the other has not: more readers, and more to ask.
        self.modules = [importlib.import_module(name) for name in self.registry.get("modules", [])]

    # -- what there is ------------------------------------------------------------------

    def packs(self):
        """{pack: {channel, reader, sources, sha256 or path}}: every pack that is registered and is there."""
        out = {}
        for channel, c in self.registry["channels"].items():
            if c.get("reader") == "tables":         # models and maps: what the release says of each file
                out[channel] = {"channel": channel, "reader": "tables", "sources": c["sources"], "file": str(Path(self.path(channel)).parent)}
                continue
            for row in self.manifest(channel):
                pack = named_by(row["file"])
                out[pack] = {"channel": channel, "reader": c.get("reader", pack), "sources": c["sources"],
                                  "sha256": row.get("unpacked_sha256") or row["sha256"], "path": c.get("folder")}
        for name, f in self.registry["files"].items():
            out[name] = {"channel": f.get("channel", name), "reader": f["reader"], "sources": f["sources"], "file": f["path"]}
        # What a compiler here makes and no channel names.
        for name, m in self.registry.get("made", {}).items():
            out[name] = {"channel": m["channel"], "reader": m["reader"], "sources": m["sources"]}
        return out

    def path(self, channel):
        """The manifest of a channel's release: named outright, or that of the release its pointer names."""
        c = self.registry["channels"][channel]
        if "manifest" in c:
            return c["manifest"]
        pointer = self.root / c["pointer"]
        tag = gate.read(pointer)["base_url"].rsplit("/", 1)[1] if pointer.is_file() else "none"
        return f"catalog/releases/{tag}/manifest.tsv"

    def manifest(self, channel):
        path = self.root / self.path(channel)
        if not path.is_file():
            return []
        with open(path, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))

    def unregistered(self):
        """Data that the registry does not know, and registered data that is gone."""
        r, out = self.registry, []
        paths = [*(self.path(c) for c in r["channels"]), *(c["pointer"] for c in r["channels"].values() if "pointer" in c), *(f["path"] for f in r["files"].values())]
        known = [*paths, *r["not-packs"]]
        numbered = re.compile(r"(.*-v)(\d+)")
        latest = {m[1]: int(m[2]) for k in paths if (m := numbered.fullmatch(str(Path(k).parent)))}
        for folder in r["watched"]:
            for path in sorted((self.root / folder).glob("*")):
                name = path.relative_to(self.root).as_posix()
                m = numbered.fullmatch(name)
                if m and int(m[2]) < latest.get(m[1], 0):       # an earlier release of the same packs
                    continue
                if not any(fnmatch.fnmatch(name, k) or k.startswith(f"{name}/") for k in known):
                    out.append(f"{name}: not registered in integrity/registry.json: a new pack needs a reader, a derivation and its expectations; {HOW}")
        for name in paths:
            if not (self.root / name).exists():
                out.append(f"{name}: registered in integrity/registry.json, and missing")
        return out

    # -- the committed manifests -----------------------------------------------------------

    def one(self, kind, pack):
        path = self.here / kind / f"{pack}.json"
        return gate.read(path) if path.is_file() else None

    def locked(self):
        """The expectations are the ones that expectations.tsv names, each with a reason and a date."""
        out, named = [], {}
        for line in (self.here / "expectations.tsv").read_text(encoding="utf-8").splitlines():
            if line.startswith("#"):
                continue
            pack, digest, date, reason = (line.split("\t") + [""] * 4)[:4]
            named[pack] = digest
            if not gate.a_date(date) or not gate.said_plainly(reason):
                out.append(f"expectations.tsv {pack}: no reason, or no date")
            elif gate.VIEWPOINT.search(reason):
                out.append(f"expectations.tsv {pack}: {gate.VIEWPOINT.search(reason)[0]!r}: data is never changed for its viewpoint")
        there = {p.stem: sha256(p.read_bytes()) for p in (self.here / "expected").glob("*.json")}
        out += [f"expected/{p}.json: changed, or new, and expectations.tsv does not say why" for p in sorted(there) if named.get(p) != there[p]]
        return out + [f"expected/{p}.json: named in expectations.tsv, and missing" for p in sorted(set(named) - set(there))]

    def allowed(self):
        """The allowlist is sound, and every rule that the expectations use is in it, for just the packs and records it says."""
        out, seen, used = [], {}, {}
        for e in self.allowlist:
            out += gate.entry_problems(e, self.root)
            if e.get("id") in seen:
                out.append(f"allowlist {e['id']}: twice")
            seen[e.get("id")] = e
        for path in sorted((self.here / "expected").glob("*.json")):
            for rule, sides in gate.read(path)["allowed"].items():
                removed, added = sides["removed"], sides["added"]
                used.setdefault(rule, {})[path.stem] = sum(s["n"] for s in (removed or added).values())
                if rule not in seen:
                    out.append(f"{path.stem}: {rule}: changes {used[rule][path.stem]} records, and allowlist.json has no entry for it")
                elif seen[rule].get("effect") in gate.EFFECTS:
                    out += [f"allowlist {rule}: {path.stem}: {why}" for why in gate.effect_problems(seen[rule], removed, added)]
        for rule, e in seen.items():
            if sorted(e.get("packs") or []) != sorted(used.get(rule, {})):
                out.append(f"allowlist {rule}: names {len(e.get('packs') or [])} packs, and is used in {', '.join(sorted(used.get(rule, {}))) or 'none'}")
            elif e.get("records") != sum(used[rule].values()):
                out.append(f"allowlist {rule}: is for {e.get('records')} records, and is used for {sum(used[rule].values())}")
        return out

    def committed(self, pack, p):
        """A pack's two manifests: that they are there, belong to this very pack, and agree."""
        expected, built = self.one("expected", pack), self.one("built", pack)
        if expected is None or built is None:
            return [f"{pack}: no integrity/{'expected' if expected is None else 'built'}/{pack}.json; {HOW}"]
        out = []
        for name in p["sources"]:
            path = self.root / name
            if not path.is_file() or expected["sources"].get(name) != sha256(path.read_bytes()):
                out.append(f"{pack}: {name} is not the one its expectations were derived from: run integrity/derive.py on the new sources")
        if "sha256" in p and built["sha256"] != p["sha256"]:
            # A published release with a known fault, whose correction is made and not yet out: that one release, by its hash, and no other.
            known = self.registry["channels"][p["channel"]].get("faulty", {})
            if known.get("manifest_sha256") == sha256((self.root / self.path(p["channel"])).read_bytes()) and gate.said_plainly(known.get("reason")) and gate.a_date(known.get("date")):
                self.notices.append(f"{pack}: {known['reason']}")
            else:
                out.append(f"{pack}: its built manifest is of another file than the one {self.path(p['channel'])} names")
        hidden = sorted(s for s, x in expected["streams"].items() if x["hidden"])
        out += [f"{pack} {s}: a source hides nothing; an allowlist entry may" for s in hidden]
        return out + self.against(pack, built["streams"], expected)

    def against(self, pack, streams, expected=None):
        expected = expected or self.one("expected", pack)
        if expected is None:
            return [f"{pack}: no integrity/expected/{pack}.json; {HOW}"]
        return gate.differences(pack, expected["streams"], streams, list(expected["allowed"].values()))

    def problems(self, read=True):
        """Everything that is wrong with the repository as it is. `read` reads the packs that the repository holds."""
        out = self.unregistered() + self.locked() + self.allowed()
        packs = self.packs()
        for kind in ("expected", "built"):
            there = {p.stem for p in (self.here / kind).glob("*.json")}
            out += [f"integrity/{kind}/{p}.json: no such pack is registered: was one dropped?" for p in sorted(there - set(packs))]
        for pack, p in packs.items():
            out += self.committed(pack, p)
        held = [pack for pack, p in packs.items() if read and self.artifact(pack, p)]
        if held:
            with ProcessPoolExecutor() as pool:
                for found in pool.map(read_one, [self.root] * len(held), held):
                    out += found
        for module in self.modules:
            out += getattr(module, "problems", lambda g: [])(self)
        return out

    def artifact(self, pack, p):
        """Where the repository itself holds the pack, if it does."""
        if "file" in p:
            return self.root / p["file"]
        for ext in (".sqlite.xz", ".jsonl.gz"):
            found = self.root / (p.get("path") or "no folder") / f"{pack}{ext}"
            if found.is_file():
                return found
        return None

    # -- packs themselves --------------------------------------------------------------------

    def artifact_problems(self, pack, p, where, fresh=False):
        """A pack's own bytes against its manifests. `fresh`: one just compiled, which built/ may not know yet."""
        with unpacked(where) as path:
            digest = digest_of(path)
            streams = gate.finished(gate.summary(readers.records(p["reader"], path)))
        out = self.against(pack, streams)
        built = self.one("built", pack)
        if not fresh and (built is None or built["sha256"] != digest):
            out.append(f"{pack}: {where.name} is not the file that integrity/built/{pack}.json is of")
        elif not fresh and built["streams"] != streams:
            out.append(f"{pack}: integrity/built/{pack}.json is not what {where.name} holds")
        self.last = {"pack": pack, "sha256": digest, "streams": streams}
        return out


def read_one(root, pack):
    g = Gate(root)
    p = g.packs()[pack]
    return g.artifact_problems(pack, p, g.artifact(pack, p))


def digest_of(path):
    if path.is_dir():
        return sha256("".join(f"{p.name}\t{sha256(p.read_bytes())}\n" for p in sorted([*path.glob("*.tsv"), *path.glob("*.jsonl")])).encode())
    return sha256(path.read_bytes())


@contextmanager
def unpacked(path):
    path = Path(path)
    if path.suffix not in (".xz", ".gz"):
        yield path
        return
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / path.stem
        data = lzma.decompress(path.read_bytes()) if path.suffix == ".xz" else gzip.decompress(path.read_bytes())
        out.write_bytes(data)
        yield out


def named_by(file):
    """The pack that a file is."""
    name = file.removesuffix(".zip").split(".sqlite")[0]
    return re.sub(r"\.jsonl(\.gz)?$", "", name)


def is_maps_pack(path):
    """A pack of maps is a ZIP that says of itself what it is made from."""
    if path.suffix != ".zip":
        return False
    with zipfile.ZipFile(path) as z:
        return "pack.json" in z.namelist()


def pack_files(folder):
    found = {}
    for path in sorted(Path(folder).iterdir()):
        if path.name.endswith((".sqlite", ".sqlite.xz", ".jsonl", ".jsonl.gz")) or is_maps_pack(path):
            found.setdefault(named_by(path.name), path)
    return found


def verify(folder, write_to=None, root=ROOT, channel=None):
    """Reads each pack of a folder against its expectations. The compilers end with this: a release that lost, hid,
    relabeled or changed anything is not a release. `write_to` takes the manifests of the packs that are sound."""
    g, out, sound = Gate(root), [], []
    registered = g.packs()
    c = g.registry["channels"].get(channel, {})
    for pack, where in pack_files(folder).items():
        p = registered.get(pack) or (channel and {"reader": c.get("reader", pack)})
        if not p or p["reader"] not in readers.READERS:
            out.append(f"{pack}: not registered in integrity/registry.json; {HOW}")
            continue
        found = g.artifact_problems(pack, p, where, fresh=True)
        out += found
        if not found:
            sound.append(g.last)
    if not pack_files(folder):
        out.append(f"{folder}: no packs")
    if out:
        raise Broken(out)
    if write_to:
        Path(write_to).mkdir(parents=True, exist_ok=True)
        for built in sound:
            gate.write(Path(write_to) / f"{built['pack']}.json", built)
    return [b["pack"] for b in sound]


def compiled(folder, channel):
    """What a compiler calls when it has written its packs."""
    folder = Path(folder)
    try:
        names = verify(folder, folder.parent / "integrity", channel=channel)
    except Broken as broken:
        for line in broken.problems[:40]:
            print(f"integrity: {line}", file=sys.stderr)
        raise SystemExit(f"integrity: {len(broken.problems)} problems: these packs are not what their sources say, and must not be released "
                         "(integrity/README.md)") from None
    print(f"integrity: {len(names)} packs hold what their sources say; their manifests are in {folder.parent / 'integrity'}")


def held(pack, where=None):
    """What a script calls when it has remade a file that the repository holds, or, with `where`, a pack in a form of its own."""
    g = Gate()
    p = g.packs()[pack]
    found = g.artifact_problems(pack, p, Path(where) if where else g.artifact(pack, p), fresh=True)
    for line in found[:40]:
        print(f"integrity: {line}", file=sys.stderr)
    if found:
        raise SystemExit(f"integrity: {pack} is not what its sources say: no build takes it (integrity/README.md)")
    print(f"integrity: {pack} holds what its sources say")


def main():
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("--packs", type=Path)
    args.add_argument("--record", type=Path)
    a = args.parse_args()
    try:
        if a.record:
            print(f"integrity: recorded {len(verify(a.record, HERE / 'built'))} packs")
            return
        g = Gate()
        problems, n = g.problems(), len(g.packs())
        for line in g.notices:
            print(f"integrity: KNOWN FAULT: {line}")
        if problems:
            raise Broken(problems)
        if a.packs:
            verify(a.packs)
    except Broken as broken:
        for line in broken.problems:
            print(f"integrity: {line}", file=sys.stderr)
        raise SystemExit(f"integrity: {len(broken.problems)} problems (integrity/README.md)") from None
    faulty = f"; {len(g.notices)} have the known faults above" if g.notices else ""
    print(f"integrity: ok: {n - len(g.notices)} packs hold what their sources say{faulty}")


if __name__ == "__main__":
    main()
