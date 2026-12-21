"""Command line for the offline GeneWars research reader."""
import argparse
import json
import sys
from pathlib import Path

from .addresses import locate, require
from .builds import report
from .index import create, load, save, summary
from .inputs import PINS
from . import notes
from . import similarity
from . import similarity_gx
from .map_reader import audit_map, read_map
from .query import at, find


def demo():
    """Run through the real MAP parser with deliberately invented data."""
    objects = [dict(number=1, base=0x1000, size=128, file_start=512, backed=64),
               dict(number=2, base=0x2000, size=32, file_start=576, backed=16)]
    rows, issues = read_map(b"""Address Publics by Value
 0001:00001004 Origin
 0001:00001004 Rival
 0001:00001060 MemoryOnly
 0002:00001004 WrongObject
""", objects)
    image = dict(objects=objects, names=rows, fixups=[])
    alternate, other_issues = read_map(b"""Address Publics by Value
 0001:00001004 Different
 0001:00001008 Origin
""", objects)
    index = {"images": {"sample": image, "other": dict(image, names=alternate)}, "files": {}}
    first = at(index, "sample", va=0x1004)
    other = at(index, "other", va=0x1004)
    comparison = find(index, "Origin")
    tail = locate(objects, va=0x1060)
    require(first["multiple_names"] and first["address"]["file"] == 516
            and not other_issues and [r["name"] for r in other["names"]] == ["Different"]
            and tail["file"] is None and [r["line"] for r in issues] == [5],
            "synthetic checks failed")
    return {"source": "synthetic, no game data", "same_address": first,
            "other_build_at_same_number": other["names"], "same_spelling": comparison,
            "memory_only": tail, "expected_rejection": issues}


def number(value):
    return int(value, 0)


def parser():
    root = argparse.ArgumentParser(prog="atlas", description=__doc__)
    commands = root.add_subparsers(dest="action", required=True)
    commands.add_parser("demo", help="try a synthetic address, ambiguity and refusal")
    builds = commands.add_parser("builds", help="report loader coverage for the seven pinned builds")
    builds.add_argument("--bin", required=True, help="folder holding the helpers bin/ files")
    notes_cmd = commands.add_parser("notes", help="lexical search over the public notes (no index needed)")
    notes_cmd.add_argument("--query", required=True)
    notes_cmd.add_argument("--limit", type=int, default=5)
    sim = commands.add_parser("similar", help="cross-build candidates from stored similarity results")
    sim.add_argument("--source", choices=("auto", "split-merge", "gx"), default="auto",
                     help="split-merge: 31-row v1.0/v1.1 table (build v10 or v11); gx: stored GX neighbour lists "
                          "(Atlas build keys; GX keys gw.d1, gw.d2, s.r also accepted). auto: split-merge for "
                          "v10/v11, otherwise gx")
    sim.add_argument("--build", help="v10/v11 for split-merge; gw.j gw.demo1 gw.v10 gw.demo2 gw.v11 s.j s.v11 for gx")
    sim.add_argument("--va", type=number, help="any address inside a stored unit (gx) or an exact region start")
    sim.add_argument("--obj", type=int, help="gx: LE object number, with --offset")
    sim.add_argument("--offset", type=number, help="gx: object-relative offset, with --obj")
    sim.add_argument("--id", help="gx: stored unit id, e.g. er2/gw.v11/1/0007df50")
    sim.add_argument("--table", help="stored region table (default: shipped split/merge extract)")
    sim.add_argument("--data", help="gx: dataset folder (default: shipped data/similar, verified against MANIFEST.json)")
    build = commands.add_parser("build", help="create a new private index")
    build.add_argument("--beta", required=True)
    build.add_argument("--v11", required=True)
    build.add_argument("--map", help="optional v1.1 helpers MAP")
    build.add_argument("--out", required=True)
    for action, help_text in (("info", "check hashes and show counts"),
                              ("audit", "list MAP conflicts and unplaced rows"),
                              ("find", "look up an exact spelling across builds"),
                              ("at", "inspect one address and its LE relocations")):
        cmd = commands.add_parser(action, help=help_text)
        cmd.add_argument("--index", required=True)
        if action in ("find", "at"):
            cmd.add_argument("--build", choices=PINS, required=action == "at")
        if action == "find":
            cmd.add_argument("--name", required=True)
        if action == "at":
            group = cmd.add_mutually_exclusive_group(required=True)
            for option in ("--va", "--file", "--offset"):
                group.add_argument(option, type=number)
            cmd.add_argument("--segment", type=number, help="LE object number, required for --offset")
    return root


def run(args):
    if args.action == "demo":
        return demo()
    if args.action == "builds":
        return report(args.bin)
    if args.action == "notes":
        return notes.search(notes.build(), args.query, args.limit)
    if args.action == "similar":
        source = args.source
        if source == "auto":
            source = "split-merge" if args.build in ("v10", "v11") and args.id is None and args.obj is None else "gx"
        if source == "gx":
            return similarity_gx.lookup(args.build, args.va, args.obj, args.offset, args.id,
                                        args.data or similarity_gx.DATA)
        require(args.build in ("v10", "v11") and args.va is not None,
                "split-merge needs --build v10|v11 and --va")
        return similarity.candidates(similarity.load(args.table or similarity.DEFAULT), args.build, args.va)
    if args.action == "build":
        index = create(args.beta, args.v11, args.map)
        save(index, args.out)
        return summary(index)
    index = load(args.index)
    if args.action == "info":
        return summary(index)
    if args.action == "audit":
        require("map" in index["files"], "no MAP supplied when this index was built")
        result = audit_map(index["images"]["gw.v11"]["names"], index["issues"])
    elif args.action == "find":
        result = find(index, args.name, args.build)
    else:
        result = at(index, args.build, va=args.va, segment=args.segment,
                    offset=args.offset, file=args.file)
    result["inputs"] = {k: v["sha256"] for k, v in index["files"].items()}
    return result


def main():
    args = parser().parse_args()
    try:
        result = run(args)
    except FileNotFoundError as exc:
        name = Path(exc.filename).name if exc.filename else "?"
        print(f"atlas: input not found: {name}", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"atlas: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
