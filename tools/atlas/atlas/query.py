"""Report all matching observations. Do not assign identity across builds."""
from .addresses import locate
from .references import references


def at(index, build, **coordinates):
    image = index["images"][build]
    address = locate(image["objects"], **coordinates)
    va = address["va"]
    address["hex_va"] = hex(va)
    address["hex_offset"] = hex(address["offset"])
    names = [row for row in image["names"] if row["va"] == va]
    return dict(build=build, address=address, names=names, multiple_names=len(names) > 1,
                names_available=build != "gw.v11" or "map" in index["files"],
                relocations=references(image, va), coverage="LE relocations only, calls not analysed")


def find(index, name, build=None):
    results = {}
    for key, image in index["images"].items():
        if build is not None and key != build:
            continue
        matches = [row for row in image["names"] if row["name"] == name]
        addresses = {r["va"] for r in matches if r["va"] is not None}
        aliases = [r for r in image["names"] if r["va"] in addresses and r["name"] != name]
        results[key] = dict(matches=matches, other_names_at_address=aliases,
                            multiple=len(matches) > 1 or bool(aliases),
                            source_available=key == "gw.j" or "map" in index["files"])
    return dict(name=name, observations=results, cross_build_identity="unresolved")
