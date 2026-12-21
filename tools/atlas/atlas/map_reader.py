"""The helpers MAP is a set of assertions, including unresolved coordinates."""
import re
from collections import Counter, defaultdict

from .addresses import locate, require


PUBLIC = re.compile(r"([0-9a-fA-F]{4}):([0-9a-fA-F]{8})[ \t]+([!-~]+)")


def read_map(data, objects):
    rows, issues = [], []
    state = "header"
    for line, raw in enumerate(data.decode("ascii").splitlines(), 1):
        text = raw.strip()
        if not text:
            continue
        if state == "header":
            if text.split() == ["Address", "Publics", "by", "Value"]:
                state = "publics"
            continue
        if state == "publics" and text.startswith("Program entry point at "):
            state = "end"
            continue
        match = PUBLIC.fullmatch(text)
        if not match or state != "publics":
            issues.append(dict(line=line, text=raw, reason="unrecognised MAP row"))
            continue
        segment, number, name = match.groups()
        obj, value = int(segment, 16), int(number, 16)
        row = dict(source="helper MAP", line=line, name=name, object=obj,
                   coordinate=f"{segment}:{number}", va=None, offset=None)
        try:
            loc = locate(objects, va=value, segment=obj)
        except ValueError:
            row["status"] = "rejected pre-based address"
            issues.append(dict(line=line, text=raw, reason=row["status"]))
        else:
            row.update(va=value, offset=loc["offset"], status="MAP assertion")
        rows.append(row)
    require(rows and state != "header", "expected a helpers Publics by Value table")
    return rows, issues


def audit_map(rows, issues):
    """Preserve aliases and repeated lines. Never nominate a winning name."""
    by_address = defaultdict(list)
    by_name = defaultdict(list)
    for row in rows:
        by_name[row["name"]].append(row["line"])
        if row["va"] is not None:
            by_address[hex(row["va"])].append(row["line"])
    return {
        "rows": len(rows), "by_object": dict(Counter(r["object"] for r in rows)),
        "repeated_names": {k: v for k, v in by_name.items() if len(v) > 1},
        "shared_addresses": {k: v for k, v in by_address.items() if len(v) > 1},
        "unresolved": issues, "convention": "segment must contain the supplied virtual address",
    }
