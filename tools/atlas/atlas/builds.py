"""Seven-build coverage report (A8). Read-only. Makes no cross-build identity.

The two-build index (gw.j, gw.v11) is unchanged. This module pins the seven
executables published in genewars-re-helpers a85d5c51 bin/, then runs the same
loader on each one. Each build is reported separately. A build whose loader
needs a convention the two-build tests do not cover is reported as
unsupported, not repaired.
"""
from hashlib import sha256
from pathlib import Path

from .addresses import layout, locate, require
from .inputs import read_input
from .references import relocations

HELPERS_REVISION = "a85d5c517b524aa4906a720330ed1435bf8b65cf"

# key: (upstream bin/ file name, family, SHA-256)
BUILDS = {
    "gw.j": ("gw-genewars-beta2-jul_1996.exe", "GW",
             "824bcf84a6bff6f3b98ec8eb94e376b37ee55eb0a2fa1dbbb3d4a3b6f3249d1e"),
    "gw.demo1": ("gw-genewars-demo1-aug_1996.exe", "GW",
                 "6a144c70b3ab60d8234507712bc8f165066657cb3517fd8d666d83b63c8be2bf"),
    "gw.v10": ("gw-genewars-1_0-sep_1996.exe", "GW",
               "4bdf296febc88984aab6939fe3f3ef3196891f0be9bcb84a9283ab3b668a60ba"),
    "gw.demo2": ("gw-genewars-demo2-sep_1996.exe", "GW",
                 "42d54a3e1ebb0d2e15664fa69ba10cc5899d3737dbdbedc8bfa389da6399d1c7"),
    "gw.v11": ("gw-genewars-1_1-nov_1996.exe", "GW",
               "2a0a51a5a8170cb7555cc0a745c08ed371c1500503d5cec08d77190d39822a3f"),
    "s.j": ("s-genewars-beta2-jul_1996.exe", "S",
            "76f872bcca0b1b68b6681af8ea68935eb06a457f3f2d1a6999079dd762ba984a"),
    # s-genewars-1_0-sep_1996.exe is the same blob as the 1.1 file.
    "s.v11": ("s-genewars-1_1-nov_1996.exe", "S",
              "67a0e626aeaf6d56ea4f2504e3c05ccfa7259997c8efc37ed8638c15dcab9b32"),
}


def inspect(key, path):
    """Pin-check one build, then report its object table and relocation count."""
    name, family, pin = BUILDS[key]
    data, meta = read_input(key, path)
    require(meta["sha256"] == pin, f"{key} executable SHA-256 mismatch")
    result = dict(build=key, family=family, upstream_file=name, sha256=pin)
    try:
        image = layout(data)
        records = relocations(data, image)
    except ValueError as exc:
        result.update(coverage="unsupported", reason=str(exc))
        return result
    objects = image["objects"]
    memory = None
    for obj in objects:
        if obj["backed"] < obj["size"]:
            memory = locate(objects, va=obj["base"] + obj["backed"])
            break
    result.update(coverage="loaded",
                  objects=[dict(number=o["number"], base=o["base"], size=o["size"],
                                flags=o["flags"], backed=o["backed"]) for o in objects],
                  relocation_records=len(records), first_memory_only=memory,
                  out_of_object=[dict(site=s, target_object=t, target_offset=o,
                                      excess=o - objects[t-1]["size"], record=r,
                                      kind="OUT_OF_OBJECT (W-2): typed, never read through")
                                 for s, t, o, w, r in records if o > objects[t-1]["size"]])
    return result


def report(folder):
    """Inspect every pinned build found under an upstream-style bin/ folder."""
    folder = Path(folder)
    builds = {}
    for key, (name, _, _) in BUILDS.items():
        path = folder / name
        builds[key] = (inspect(key, path) if path.is_file()
                       else dict(build=key, coverage="missing", upstream_file=name))
    return dict(helpers_revision=HELPERS_REVISION, identity="none: per-build facts only",
                builds=builds)
