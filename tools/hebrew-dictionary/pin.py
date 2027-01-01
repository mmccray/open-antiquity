"""Name the built dataset this release is compiled from, file by file: python3 tools/hebrew-dictionary/pin.py DIST COMMIT"""
import hashlib
import json
import sys
from pathlib import Path

dist, commit = Path(sys.argv[1]), sys.argv[2]
files = {p.relative_to(dist).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(dist.glob("*/*.jsonl"))}
if not files:
    raise SystemExit("no */*.jsonl in %s" % dist)
value = {"about": "The built dataset 'linked Hebrew dictionary' (src/build.py of its own repository, which is not public yet): its commit, and the SHA-256 of every file read.",
         "revision": commit, "files": files}
(Path(__file__).parent / "sources.json").write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")
print(len(files), "files")
