"""Cross-build candidates read from stored similarity results (plain text, no index, no GPU).

The input is a stored region table (`build,obj,start_hex,...,rule,partner_start_hex`). The
grouping rule that produced it compared generalised instruction tokens (opcode and operand
kinds, immediates and addresses masked) with difflib and kept a group at ratio >= THRESHOLD.
That threshold is a selection rule, not a probability. Everything returned is a candidate,
never an identity; findings need their own decision and evidence-rule review.
"""
import csv
import hashlib
from pathlib import Path

THRESHOLD = 0.90
METHOD = "generalised instruction tokens, difflib ratio >= 0.90 over 2-4 adjacent regions"
DEFAULT = Path(__file__).resolve().parent.parent / "examples" / "similarity" / "split_merge.csv"
LABEL = "candidate (not an identity)"


def load(path=DEFAULT):
    path = Path(path)
    links = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            partners = [p for p in (row.get("partner_start_hex") or "").split(";") if p]
            if partners:
                links[(row["build"], int(row["start_hex"], 16))] = {
                    "rule": row["rule"], "partners": [int(p, 16) for p in partners]}
    return {"path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "links": links}


def other(build):
    return {"v10": "v11", "v11": "v10"}[build]


def candidates(table, build, va, drop=()):
    """Return the group for one region start. `drop` removes (build, va) links before lookup."""
    dropped = set(drop)
    links = {k: v for k, v in table["links"].items() if k not in dropped}
    link = links.get((build, va))
    result = {"build": build, "va": hex(va), "label": LABEL, "method": METHOD,
              "threshold": THRESHOLD, "source": {"path": table["path"], "sha256": table["sha256"]}}
    if link is None:
        return {**result, "candidates": [], "shape": "none", "consistent": False,
                "note": "no stored link at this exact start; a shifted boundary is not matched"}
    # One-to-many test: every partner must point back here, or the grouping is inconsistent.
    peer = other(build)
    back = all((peer, p) in links and va in links[(peer, p)]["partners"] for p in link["partners"])
    group = sorted({va} | {s for p in link["partners"] for s in links.get((peer, p), {}).get("partners", [])})
    if len(link["partners"]) > 1:
        shape = "one-to-many"
    elif len(group) > 1:
        shape = "many-to-one"
    else:
        shape = "one-to-one"
    return {**result, "rule": link["rule"], "shape": shape, "consistent": back,
            "group_here": [hex(g) for g in group], "candidates": [hex(p) for p in link["partners"]]}


def carry(table, names, build, va, drop=()):
    """Carry a name across only through a consistent stored link; otherwise refuse."""
    found = candidates(table, build, va, drop)
    name = names.get((build, va))
    if not name or not found["consistent"]:
        return {"name": None, "reason": "no consistent supporting link", "from": found}
    return {"name": name, "to": found["candidates"], "status": LABEL, "from": found}
