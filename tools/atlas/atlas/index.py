"""Rebuildable local cache. It contains no executable bytes."""
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .addresses import layout, require
from .inputs import PINS, read_input
from .map_reader import read_map
from .publics import read_publics
from .references import relocations

SCHEMA = 1


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def revision():
    return digest({p.name: p.read_text(encoding="utf-8") for p in
                   Path(__file__).parent.glob("*.py")})


def create(beta, retail, map_path=None):
    files = {}
    images = {}
    for build, path in (("gw.j", beta), ("gw.v11", retail)):
        data, files[build] = read_input(build, path)
        image = layout(data)
        images[build] = dict(objects=image["objects"], fixups=relocations(data, image),
                             names=read_publics(data, image) if build == "gw.j" else [])
    issues = []
    if map_path is not None:
        data, files["map"] = read_input("map", map_path)
        retail_image = images["gw.v11"]
        retail_image["names"], issues = read_map(data, retail_image["objects"])
    return dict(schema=SCHEMA, reader=revision(), files=files, images=images, issues=issues)


def summary(index):
    return {
        "schema": index["schema"], "reader": index["reader"],
        "inputs": {k: v["sha256"] for k, v in index["files"].items()},
        "logical_sha256": digest(index["images"]),
        "builds": {key: {"rows": len(img["names"]), "relocation_records": len(img["fixups"])}
                   for key, img in index["images"].items()},
        "map_issues": index["issues"],
    }


def publish(source, dest):
    # On Windows rename is exclusive, including on volumes without hard links.
    if os.name == "nt":
        os.rename(source, dest)
    else:
        os.link(source, dest)


def save(index, dest):
    dest = Path(dest)
    require(not dest.is_symlink() and all(dest.resolve() != Path(f["path"])
            for f in index["files"].values()), "output aliases an input")
    # Publish only a complete, flushed file. Never overwrite an unrelated file.
    require(not dest.exists(), "output already exists, choose a new index path")
    document = {"digest": digest(index), "index": index}
    tmp = NamedTemporaryFile(dir=dest.parent, delete=False, mode="w", encoding="utf-8")
    try:
        with tmp:
            json.dump(document, tmp, separators=(",", ":"))
            tmp.flush()
            os.fsync(tmp.fileno())
        publish(tmp.name, dest)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def load(path):
    # Only open locally built indexes. The digest detects damage, not forgery.
    with Path(path).open(encoding="utf-8") as stream:
        document = json.load(stream)
    index = document["index"]
    require(document["digest"] == digest(index), "index checksum mismatch")
    require(index["schema"] == SCHEMA and index["reader"] == revision(), "stale index version")
    files = index["files"]
    require(set(files) in (set(PINS), set(PINS) | {"map"}), "unexpected index inputs")
    for key, saved in files.items():
        _, current = read_input(key, saved["path"])
        require(current == saved, f"stale {key} input")
    return index
