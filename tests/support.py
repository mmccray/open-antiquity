"""Shared by the tests: the good fixture, edits to it, and a ban on network access."""
import base64
import json
import shutil
import socket
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GOOD = HERE / "fixtures/good"
sys.path.insert(0, str(ROOT / "tools"))
sys.dont_write_bytecode = True

# demo.sqlite.xz of the good fixture. It unpacks to "demo pack\n".
PACK = base64.b64decode('/Td6WFoAAATm1rRGAgAhARYAAAB0L+WjAQAJZGVtbyBwYWNrCgAAAPqmzMLgFyoLAAEiChUa4WcftvN9AQAAAAAEWVo=')


def _no_network(*args, **kwargs):
    raise AssertionError("tests must not use the network")


# multiprocessing on Linux uses local Unix sockets; all network sockets remain blocked.
_connect = socket.socket.connect

def _local_only(self, address):
    if hasattr(socket, "AF_UNIX") and self.family == socket.AF_UNIX:
        return _connect(self, address)
    return _no_network()

socket.socket.connect = _local_only
socket.create_connection = _no_network
socket.getaddrinfo = _no_network


def copy_good(folder):
    root = Path(folder) / "repository"
    shutil.copytree(GOOD, root)
    return root


def apply(root, edit):
    path = root / edit["file"]
    path.parent.mkdir(parents=True, exist_ok=True)
    if "text" in edit:  # in pieces, so that the fixture file itself holds nothing forbidden
        path.write_text("".join(edit["text"]), encoding="utf-8")
    elif "append" in edit:
        with open(path, "a", encoding="utf-8") as f:
            f.write("".join(edit["append"]))
    elif "size" in edit:
        with open(path, "wb") as f:
            f.truncate(edit["size"])
    elif "remove" in edit:
        path.unlink()
    else:
        value = json.loads(path.read_text(encoding="utf-8"))
        *way, last = edit.get("set") or edit["delete"]
        at = value
        for key in way:
            at = at[key]
        if "set" in edit:
            at[last] = edit["value"]
        else:
            del at[last]
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

import check_licenses  # noqa: E402

# The good fixture has an old release under ODbL, as the real repository has. Tied to its file, like the real one.
check_licenses.LEGACY_RESTRICTED[("tiles-v1", "old.zip", "7d03f693bccb4da6f0a99aa7c56df1215480948ad7a65f4c2ed7f1c91bd9fa56")] = {"ODbL-1.0"}
