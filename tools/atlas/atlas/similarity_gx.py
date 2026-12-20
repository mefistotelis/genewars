"""Stored GX neighbour lists, looked up by address or unit id (A10, Route A1). Stdlib only.

The shipped data (`data/similar/`) holds, per code unit, its id, build, object and object-relative spans, and
the ten stored cross-build neighbours with their corroboration numbers. It holds no instruction bytes,
mnemonics, listing text, masked text or vectors. Nothing here scores, tokenises or embeds code; a lookup
returns what the frozen 2026-11-10 run stored. Every neighbour is a candidate (LEAD, authority NONE) and never
an identity; no name is carried across.

Three outcomes are kept apart and never merged:
  not_indexed             the build, address or id is not inside any stored unit (or object, or build);
  indexed_no_candidates   a stored unit exists but has zero stored neighbours;
  candidates              at least one stored unit with stored neighbours.
"""
import gzip
import hashlib
import json
from pathlib import Path

from .builds import BUILDS

DATA = Path(__file__).resolve().parent.parent / "data" / "similar"
LABEL = "candidate (LEAD, authority NONE, not an identity)"
LIMITATIONS = (
    "Neighbours come from embeddings of masked listing text, truncated at 2,400 characters; the masking is heuristic.",
    "About three in four unit texts duplicate another text, so equal cosines (ties) are common; the stored order "
    "inside a tie (build order gw.j, gw.d1, gw.v10, gw.d2, gw.v11, s.j, s.r, then unit id) carries no meaning.",
    "Completeness of the unit set is UNKNOWN: an address outside every stored unit says nothing about the code there.",
    "The run is frozen (2026-11-10, rule gx-neighbours-1); it is not recomputed and not rescored here.",
    "Cosine, size ratio, call Jaccard and shared constants are lexical corroboration, not relocated-target equivalence.",
    "A candidate is a lead for a person to check. It is not a match, not an identity and carries no name.",
)
# GX build key -> Atlas key. GX s.r is the S retail blob: the same bytes as Atlas s.v11 (and the S 1.0 file).
GX_TO_ATLAS = {"gw.j": "gw.j", "gw.d1": "gw.demo1", "gw.v10": "gw.v10", "gw.d2": "gw.demo2",
               "gw.v11": "gw.v11", "s.j": "s.j", "s.r": "s.v11"}
ATLAS_TO_GX = {v: k for k, v in GX_TO_ATLAS.items()}
STREAM = {"gw.j": "gw", "gw.d1": "gw", "gw.v10": "gw", "gw.d2": "gw", "gw.v11": "gw", "s.j": "sexe", "s.r": "sexe"}
_CACHE = {}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def resolve_build(name):
    """Accept an Atlas key (gw.demo1, s.v11, ...) or a GX key (gw.d1, s.r, ...); return the GX key."""
    if name in ATLAS_TO_GX:
        return ATLAS_TO_GX[name]
    if name in GX_TO_ATLAS:
        return name
    return None


def _jsonl_gz(path):
    with gzip.open(path, "rt", encoding="ascii") as handle:
        return [json.loads(line) for line in handle]


def verify(folder=DATA):
    """Check every file against MANIFEST.json (sha256, size, and row count) or raise ValueError."""
    folder = Path(folder)
    manifest = json.loads((folder / "MANIFEST.json").read_text(encoding="ascii"))
    for name, meta in manifest["files"].items():
        path = folder / name
        _require(path.is_file(), f"similar data: {name} is missing")
        data = path.read_bytes()
        _require(len(data) == meta["bytes"] and hashlib.sha256(data).hexdigest() == meta["sha256"],
                 f"similar data: {name} does not match MANIFEST.json (sha256 mismatch)")
    return manifest


def load(folder=DATA):
    """Verify, then load units and builds (neighbour streams load on first use)."""
    folder = Path(folder).resolve()
    if folder not in _CACHE:
        manifest = verify(folder)
        units = _jsonl_gz(folder / "units.jsonl.gz")
        _require(len(units) == manifest["files"]["units.jsonl.gz"]["rows"], "similar data: unit row count differs")
        builds = json.loads((folder / "builds.json").read_text(encoding="ascii"))
        for gx, atlas_key in GX_TO_ATLAS.items():
            _require(builds["builds"][gx]["sha256"] == BUILDS[atlas_key][2],
                     f"similar data: {gx} pin differs from atlas.builds {atlas_key}")
        by_id, by_build = {}, {}
        for i, unit in enumerate(units):
            by_id[unit["id"]] = i
            for lo, hi in unit["spans"]:
                by_build.setdefault((unit["build"], unit["object"]), []).append((lo, hi, i))
        _CACHE[folder] = {"folder": folder, "manifest": manifest, "units": units, "builds": builds["builds"],
                          "builds_doc": builds, "by_id": by_id, "by_build": by_build, "streams": {}}
    return _CACHE[folder]


def _stream(data, stream):
    if stream not in data["streams"]:
        rows = _jsonl_gz(data["folder"] / f"neighbours_{stream}.jsonl.gz")
        data["streams"][stream] = {row[0]: row[1] for row in rows}
    return data["streams"][stream]


def _base(data, gx, obj):
    for o in data["builds"][gx]["objects"]:
        if o["number"] == obj:
            return o["base"]
    return None


def identity(data, gx):
    b = data["builds"][gx]
    return {"atlas_key": b["atlas_key"], "gx_key": gx, "family": b["family"],
            "upstream_file": b["upstream_file"], "sha256": b["sha256"]}


def _unit_view(data, index):
    unit = data["units"][index]
    gx = unit["build"]
    base = _base(data, gx, unit["object"])
    return {"id": unit["id"], "build": identity(data, gx), "object": unit["object"],
            "object_base": None if base is None else hex(base), "spans": unit["spans"],
            "va_spans": None if base is None else [[hex(base + lo), hex(base + hi)] for lo, hi in unit["spans"]]}


def _neighbour(data, rank, row):
    index, cosine, exact, size_ratio, jaccard, shared = row
    return {"rank": rank, **_unit_view(data, index), "cosine": cosine, "exact_text": bool(exact),
            "size_ratio": size_ratio, "call_jaccard": jaccard, "shared_constants": shared,
            "label": LABEL}


def _unit_result(data, index):
    unit = data["units"][index]
    rows = _stream(data, STREAM[unit["build"]]).get(index, [])
    cands = [_neighbour(data, rank, row) for rank, row in enumerate(rows, 1)]
    groups = {}
    for c in cands:
        groups.setdefault(c["cosine"], []).append(c["rank"])
    ties = [{"cosine": cos, "ranks": ranks} for cos, ranks in groups.items() if len(ranks) > 1]
    for c in cands:
        c["tied_with_ranks"] = [r for r in groups[c["cosine"]] if r != c["rank"]]
    return {"outcome": "candidates" if cands else "indexed_no_candidates", "unit": _unit_view(data, index),
            "candidates": cands, "ties": ties,
            "tie_note": "equal cosine: these candidates are not ordered by evidence; none is preferred" if ties else None}


def provenance(data):
    m = data["manifest"]
    return {"export_version": m["export_version"], "frozen_run": m["frozen_run"],
            "generator_rule_version": m["generator_rule_version"], "generator_git_rev": m["generator_git_rev"],
            "exporter_git_rev": m["exporter_git_rev"],
            "dataset_sha256": {n: f["sha256"] for n, f in m["files"].items()},
            "gx_report_sha256": m["gx_report"]["sha256"],
            "source_sha256": {k: v for k, v in m["source_sha256"].items()
                              if k.startswith(("neighbours_", "P12A", "texts_"))},
            "object_bases_source": data["builds_doc"]["source"], "build_note": data["builds_doc"]["note"]}


def lookup(build=None, va=None, obj=None, offset=None, unit_id=None, folder=DATA):
    """Return every stored unit containing the address (or the id), each with its stored candidates."""
    data = load(folder)
    result = {"label": LABEL, "limitations": list(LIMITATIONS), "provenance": provenance(data)}
    if unit_id is not None:
        _require(build is None and va is None and obj is None and offset is None,
                 "--id cannot be combined with --build, --va, --obj or --offset")
        query = {"id": unit_id}
        hits = [data["by_id"][unit_id]] if unit_id in data["by_id"] else []
        why = None if hits else "id is not a stored unit id"
    else:
        _require(build is not None, "--build is required unless --id is given")
        gx = resolve_build(build)
        if gx is None:
            return {**result, "outcome": "not_indexed", "query": {"build": build},
                    "reason": "build is not covered by the stored neighbour lists", "units": [],
                    "covered_builds": {k: identity(data, k) for k in GX_TO_ATLAS}}
        _require((va is None) != (offset is None), "give exactly one of --va or --obj with --offset")
        if va is not None:
            hit = [o for o in data["builds"][gx]["objects"] if o["base"] <= va < o["base"] + o["size"]]
            query = {"build": identity(data, gx), "va": hex(va)}
            if not hit:
                return {**result, "outcome": "not_indexed", "query": query, "units": [],
                        "reason": "address is outside every LE object of this build"}
            obj, offset = hit[0]["number"], va - hit[0]["base"]
        else:
            _require(obj is not None, "--offset needs --obj")
            query = {"build": identity(data, gx), "object": obj}
            if _base(data, gx, obj) is None:
                return {**result, "outcome": "not_indexed", "query": {**query, "offset": hex(offset)}, "units": [],
                        "reason": "object number does not exist in this build"}
        query.update(object=obj, offset=hex(offset))
        hits = sorted({i for lo, hi, i in data["by_build"].get((gx, obj), []) if lo <= offset < hi})
        why = None if hits else "address is not inside any stored unit span (gap, or object not covered)"
    if not hits:
        return {**result, "outcome": "not_indexed", "query": query, "units": [], "reason": why}
    units = [_unit_result(data, i) for i in hits]
    outcomes = {u["outcome"] for u in units}
    return {**result, "query": query, "outcome": "candidates" if "candidates" in outcomes else "indexed_no_candidates",
            "unit_outcomes": [u["outcome"] for u in units], "units": units,
            "ambiguous": len(units) > 1,
            "ambiguity_note": ("the address lies inside more than one stored unit; all are returned and none is chosen"
                               if len(units) > 1 else None)}
