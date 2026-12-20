#!/usr/bin/env python3
"""Rebuild and compare the production selector replay from GW.EXE alone.

REVIEW_REQUIRED, authority NONE.  Standard library only.  Nothing in the
checkout outside tools/atlas/examples/selector/ is read, and nothing in it is
written: --out must be a folder outside the checkout.

    python -B reproduce.py --exe PATH/GW.EXE --toolchain C:/msys64/mingw32/bin --out OUTSIDE_CHECKOUT/selector

What it does, in order:
  1. verifies the SHA-256 of --exe (the pinned v1.1 patched executable);
  2. decodes the LE image and fixups from the exe itself (no unpacked/ files);
  3. checks the selector region and its four shared callees by decoding;
  4. emits original-code regions and a DGROUP image as assembler text, builds
     the replacement exe and a deliberately wrong "both sides original" exe;
  5. reads the LINKED machine code of each exe to see which code each arm
     calls, and refuses a build whose arms are not as declared;
  6. runs the replacement exe, evaluates the tie case, the reversed tie
     rule, the faulty variants and the counts;
  7. repeats steps 1-6 from scratch --runs times and compares the runs.

Generated assembler, regions and executables stay under --out.  Do not share them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECKOUT = HERE.parents[3]
PINNED_SHA256 = "2a0a51a5a8170cb7555cc0a745c08ed371c1500503d5cec08d77190d39822a3f"

OBJ3_FLAT = 0x100000          # flat address of object 3 (DGROUP) in this build
DG_TOTAL = 0xA8C50            # object 3 virtual size
INIT_END = 0x12860            # initialised part of DGROUP kept in the image

# name, flat entry, size, expected direct callers (flat call sites)
REGIONS = [
    ("gwmg_sel_asm", 0x2B990, 634, [0x2B3A1, 0x2B5DE, 0x2B63C]),
    ("gwmg_76a50", 0x76A50, 378, [0x2BBF1, 0x934B9]),
    ("gwmg_682e0", 0x682E0, 144, [0x76B62]),
    ("gwmg_368b0", 0x368B0, 204, [0x68365]),
    ("gwmg_36560", 0x36560, 437, [0x3696F]),
]
INTERNAL_EDGES = [
    ("gwmg_sel_asm", 0x2BBF1, "gwmg_76a50"),
    ("gwmg_76a50", 0x76B62, "gwmg_682e0"),
    ("gwmg_682e0", 0x68365, "gwmg_368b0"),
    ("gwmg_368b0", 0x3696F, "gwmg_36560"),
]
FAULT_KILL = {"P1": "K_P1KILL", "P2": "K_P2KILL", "P3": "K_P3KILL", "P4": "K_NEG_LANE",
              "P5": "K_SLOT_NEG", "P6": "K_ALLQ5", "P7": "K_TIE", "P8": "K_PLAYER3"}
LINK_EXTRA = ["-Wl,--no-insert-timestamp", "-Wl,--disable-dynamicbase"]


class Refused(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Refused(msg)


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- LE decode ----

def u8(b, o): return b[o]
def u16(b, o): return struct.unpack_from("<H", b, o)[0]
def s16(b, o): return struct.unpack_from("<h", b, o)[0]
def u32(b, o): return struct.unpack_from("<I", b, o)[0]


def parse_le(data):
    """Objects, flat image (preferred bases, zero fill) and fixup records."""
    need(data[:2] == b"MZ", "not an MZ executable")
    h = u32(data, 0x3C)
    need(data[h:h + 2] == b"LE", "no LE header")
    le = data[h:]
    n, ps, last = u32(le, 0x14), u32(le, 0x28), u32(le, 0x2C)
    ot, count, pm = u32(le, 0x40), u32(le, 0x44), u32(le, 0x48)
    fp, fr, im, dp = u32(le, 0x68), u32(le, 0x6C), u32(le, 0x70), u32(le, 0x80)
    need(ps == 4096 and 0 < count < 64, "unexpected page size or object count")
    for p in range(1, n + 1):          # identity page map only
        e = le[pm + (p - 1) * 4: pm + p * 4]
        need(int.from_bytes(e[:3], "big") == p and e[3] == 0, "page map is not the identity")
    objects = []
    for i in range(count):
        b = ot + i * 24
        objects.append({"index": i + 1, "size": u32(le, b), "addr": u32(le, b + 4),
                        "flags": u32(le, b + 8), "mapidx": u32(le, b + 12),
                        "mapsize": u32(le, b + 16)})
    flat = bytearray(max(o["addr"] + o["size"] for o in objects))
    for o in objects:
        for j in range(o["mapsize"]):
            p = o["mapidx"] + j
            size = min(ps, o["size"] - j * ps)
            used = min(size, last if p == n else ps)
            if used <= 0:
                continue
            src = dp + (p - 1) * ps
            flat[o["addr"] + j * ps: o["addr"] + j * ps + used] = data[src:src + used]
    # fixup records (LE fixup record table, one list per page)
    offs = [u32(le, fp + i * 4) for i in range(n + 1)]
    rec = le[fr:im]
    fixups = []
    for page in range(1, n + 1):
        o = next((x for x in objects if x["mapidx"] <= page < x["mapidx"] + x["mapsize"]), None)
        need(o is not None, f"page {page} has no object")
        base = o["addr"] + (page - o["mapidx"]) * ps
        pos, end = offs[page - 1], offs[page]
        while pos < end:
            src, flags = rec[pos], rec[pos + 1]
            pos += 2
            lst = bool(src & 0x20)
            if lst:
                cnt = rec[pos]
                pos += 1
            else:
                so = [s16(rec, pos)]
                pos += 2
            ttype = flags & 3
            tobj = toff = None
            if ttype == 0:
                if flags & 0x40:
                    tobj, pos = u16(rec, pos), pos + 2
                else:
                    tobj, pos = rec[pos], pos + 1
                if (src & 0x0F) != 2:
                    if flags & 0x10:
                        toff, pos = u32(rec, pos), pos + 4
                    else:
                        toff, pos = u16(rec, pos), pos + 2
            else:
                raise Refused("non-internal fixup record; not handled by this reader")
            if flags & 4:
                pos += 4 if flags & 0x20 else 2
            if lst:
                so = []
                for _ in range(cnt):
                    so.append(s16(rec, pos))
                    pos += 2
            for x in so:
                fixups.append({"source_addr": base + x, "src_type": src & 0x0F,
                               "target_obj": tobj, "target_off": toff})
        need(pos == end, f"fixup page {page} not fully consumed")
    return {"objects": objects, "flat": bytes(flat), "fixups": fixups}


# --------------------------------------------------------------- toolchain ----

class Tools:
    def __init__(self, d):
        d = Path(d)
        self.dir = d
        for n in ("gcc", "as", "nm", "objdump"):
            p = d / f"{n}.exe"
            need(p.is_file(), f"toolchain: {p} not found")
            setattr(self, "asm" if n == "as" else n, str(p))
        self.env = dict(os.environ)
        self.env["PATH"] = str(d) + os.pathsep + self.env.get("PATH", "")
        v = self.run([self.gcc, "--version"]).stdout.splitlines()[0]
        m = self.run([self.gcc, "-dumpmachine"]).stdout.strip()
        need(m.startswith("i686"), f"toolchain is not 32-bit: {m}")
        self.version = f"{v} [{m}]"

    def run(self, cmd, cwd=None):
        return subprocess.run(cmd, cwd=cwd, env=self.env, capture_output=True, text=True)


def parse_insns(text):
    rows, pending = {}, None
    for line in text.splitlines():
        if ":\t" not in line:
            continue
        parts = line.split("\t")
        a = parts[0].strip()
        if not a.endswith(":"):
            continue
        try:
            addr = int(a[:-1], 16)
        except ValueError:
            continue
        toks = parts[1].split() if len(parts) >= 2 else []
        if not toks or not all(len(t) == 2 for t in toks):
            continue
        txt = parts[2].strip() if len(parts) >= 3 else ""
        if txt:
            if pending:
                rows[pending[0]] = (pending[1], pending[2])
            pending = [addr, bytes.fromhex("".join(toks)), txt]
        elif pending:
            pending[1] += bytes.fromhex("".join(toks))
    if pending:
        rows[pending[0]] = (pending[1], pending[2])
    return rows


def linear_tiles(tools, flat, entry, size, tmp):
    tmp.write_bytes(flat[entry:entry + size])
    out = tools.run([tools.objdump, "-D", "-b", "binary", "-m", "i386",
                     f"--adjust-vma=0x{entry:x}", str(tmp)])
    need(out.returncode == 0, "objdump failed")
    rows = parse_insns(out.stdout)
    seq, a = [], entry
    while a < entry + size:
        need(a in rows, f"linear decode does not tile {entry:#x}+{size} at {a:#x}")
        nb, txt = rows[a]
        seq.append((a, len(nb), txt))
        a += len(nb)
    need(a == entry + size, "linear decode overruns the region")
    return seq


# ----------------------------------------------------------- placement checks --

def check_inputs(le, tools, out):
    """Decode-level checks on the five regions and the three reported callers."""
    flat, fx = le["flat"], le["fixups"]
    rep = {"regions": {}, "callers_of_2b990": {}}
    spans = {n: (e, e + s) for n, e, s, _ in REGIONS}
    cells = set()
    nfix = 0
    for name, entry, size, callers in REGIONS:
        seq = linear_tiles(tools, flat, entry, size, out / "tmp_lin.bin")
        need(seq[-1][2].startswith("ret"), f"{name}: region does not end in ret")
        bad = [t for _, _, t in seq if t.split()[0] in
               ("int", "iret", "hlt", "into", "bound", "lsl", "lar")]
        need(not bad, f"{name}: DOS-boundary opcode {bad}")
        lo, hi = spans[name]
        rows = [f for f in fx if lo <= f["source_addr"] < hi]
        need(all(f["target_obj"] == 3 and f["src_type"] == 7 for f in rows),
             f"{name}: fixup that is not a 32-bit DGROUP reference")
        for f in rows:
            site = f["source_addr"]
            need(u32(flat, site) == f["target_off"], f"{name}: operand at {site:#x} != target")
            need(any(a <= site and site + 4 <= a + n for a, n, _ in seq),
                 f"{name}: fixup crosses an instruction boundary")
            cells.add(f["target_off"])
        nfix += len(rows)
        # byte-level census of E8/E9 rel32 into this entry across object 1
        o1 = 0x10000
        sites = []
        for m in range(o1, o1 + 911664 - 5):
            if flat[m] in (0xE8, 0xE9):
                if m + 5 + struct.unpack_from("<i", flat, m + 1)[0] == entry:
                    sites.append((m, flat[m]))
        need(all(c in [m for m, _ in sites] for c in callers),
             f"{name}: expected caller site missing")
        rep["regions"][name] = {"entry": hex(entry), "size": size,
                                "instructions": len(seq), "dg_refs": len(rows),
                                "rel32_sites": [f"{hex(m)}:{'call' if op == 0xE8 else 'jmp'}"
                                                for m, op in sites]}
        if name == "gwmg_sel_asm":
            for c in callers:
                rep["callers_of_2b990"][hex(c)] = flat[c] == 0xE8
    need(nfix == 33, f"expected 33 DGROUP references in the five regions, got {nfix}")
    rep["dgroup_references"] = nfix
    rep["distinct_dg_cells"] = len(cells)
    rep["note"] = ("region sizes are the historical figures, confirmed by a linear decode that "
                   "tiles each region and ends in ret; no CFG extent walk is repeated here")
    return rep, sorted(cells)


# ------------------------------------------------------------------ emission ---

def emit(le, cells, out):
    flat, fx = le["flat"], le["fixups"]
    lines = [".section .data", ".align 32", ".globl _gwre_dgroup_image",
             "_gwre_dgroup_image:", ".globl _gwre_dgroup_init", "_gwre_dgroup_init:"]
    cursor = 0
    for off in cells:
        need(off < DG_TOTAL, f"dg cell {off:#x} outside DGROUP")
        if cursor < INIT_END:
            end = min(off, INIT_END)
            chunk = flat[OBJ3_FLAT + cursor:OBJ3_FLAT + end]
            if chunk:
                lines.append(".byte " + ",".join(f"0x{b:02x}" for b in chunk))
            cursor = end
        if cursor < off:
            lines.append(f".space 0x{off - cursor:x}")
            cursor = off
        lines += [f".globl _gwre_dg_{off:x}", f"_gwre_dg_{off:x}:"]
    if cursor < INIT_END:
        chunk = flat[OBJ3_FLAT + cursor:OBJ3_FLAT + INIT_END]
        lines.append(".byte " + ",".join(f"0x{b:02x}" for b in chunk))
        cursor = INIT_END
    lines.append(f".space 0x{DG_TOTAL - cursor:x}")
    dgroup_s = "\n".join(lines) + "\n"

    edge_sites = {}
    for rname, site, dname in INTERNAL_EDGES:
        edge_sites.setdefault(rname, {})[site] = dname
    parts = [".text", ".code32"]
    subs = 0
    for name, entry, size, _ in REGIONS:
        lo, hi = entry, entry + size
        tgt = {f["source_addr"]: f["target_off"] for f in fx if lo <= f["source_addr"] < hi}
        edges = edge_sites.get(name, {})
        parts += [f".globl _{name}", f"_{name}:"]
        cur = lo
        for site in sorted(set(tgt) | set(edges)):
            need(cur <= site and site + 4 <= hi, f"{name}: site {site:#x} out of order")
            if flat[cur:site]:
                parts.append(".byte " + ",".join(f"0x{b:02x}" for b in flat[cur:site]))
            if site in edges:
                need(flat[site] == 0xE8, f"{name}: cascade edge at {site:#x} is not a call")
                parts += [".byte 0xe8", f".long _{edges[site]} - . - 4"]
                cur = site + 5
            else:
                parts.append(f".long _gwre_dg_{tgt[site]:x}")
                cur = site + 4
            subs += 1
        if flat[cur:hi]:
            parts.append(".byte " + ",".join(f"0x{b:02x}" for b in flat[cur:hi]))
    parts += [THUNKS_S, CELLS_S]
    (out / "regions.s").write_text("\n".join(parts) + "\n", encoding="utf-8")
    (out / "dgroup.s").write_text(dgroup_s, encoding="utf-8")
    return subs


def build(tools, out, name, defines, selector=None):
    for src in ("regions", "dgroup"):
        r = tools.run([tools.asm, "--32", "-o", str(out / f"{src}.o"), str(out / f"{src}.s")])
        need(r.returncode == 0, f"assemble {src} failed: {r.stderr[-800:]}")
    exe = out / f"{name}.exe"
    r = tools.run([tools.gcc, "-m32", "-std=gnu99", "-O0", *LINK_EXTRA, *defines,
                   "-o", str(exe), str(HERE / "harness.c"), str(selector or HERE / "selector.c"),
                   str(out / "regions.o"), str(out / "dgroup.o")])
    need(r.returncode == 0, f"link {name} failed: {r.stderr[-1500:]}")
    return exe


# ------------------------------------------------- attribution in linked code --

def decode_calls(tools, exe, lo, hi):
    """(address, opcode, target) for every direct call (E8) and jmp (E9) that
    objdump decodes between lo and hi in the linked program.  Instruction
    decoding, so data bytes that happen to equal 0xE8 are not counted."""
    text = tools.run([tools.objdump, "-d", f"--start-address={lo:#x}",
                      f"--stop-address={hi:#x}", str(exe)]).stdout
    res = []
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) < 3 or not parts[0].strip().endswith(":"):
            continue
        words = parts[2].split()
        if len(words) > 1 and words[0] in ("call", "jmp") and not words[1].startswith("*"):
            try:
                target = int(words[1], 16)
            except ValueError:
                continue
            res.append((int(parts[0].strip()[:-1], 16),
                        0xE8 if words[0] == "call" else 0xE9, target))
    return res


def analyze_arms(main_calls, targets, region_vas):
    """Pure decision on main's call edges.  Returns a list of problems."""
    sites = {k: [m for m, op, t in main_calls if op == 0xE8 and t == v]
             for k, v in targets.items()}
    problems = []
    if len(sites["armA_original"]) != 1:
        problems.append(f"Arm A dispatch wrong: main has {len(sites['armA_original'])} "
                        "calls to the original-code thunk (expected exactly 1)")
    if len(sites["armB_replacement"]) == 0:
        problems.append("Arm B never calls the replacement function: both sides "
                        "run the original code")
    elif len(sites["armB_replacement"]) > 1:
        problems.append("Arm B dispatch ambiguous: several calls to the replacement")
    if len(sites["nc1_neutralized"]) != 1:
        problems.append(f"NC1 dispatch wrong: {len(sites['nc1_neutralized'])} calls")
    if not problems:
        a, b, n = (sites["armA_original"][0], sites["armB_replacement"][0],
                   sites["nc1_neutralized"][0])
        if not a < b < n:
            problems.append("dispatch order is not Arm A < Arm B < NC1")
    direct = [(hex(m), hex(t)) for m, op, t in main_calls
              if any(lo <= t < hi for lo, hi in region_vas)]
    if direct:
        problems.append(f"main calls emitted original code directly: {direct}")
    return problems, sites


def attribution(tools, exe, le):
    flat = le["flat"]
    nm = {}
    for line in tools.run([tools.nm, str(exe)]).stdout.splitlines():
        p = line.split()
        if len(p) == 3:
            nm[p[2]] = int(p[0], 16)
    secs = {}
    for line in tools.run([tools.objdump, "-h", str(exe)]).stdout.splitlines():
        p = line.split()
        if len(p) >= 7 and p[1] in (".text", ".data"):
            secs[p[1]] = (int(p[3], 16), int(p[5], 16), int(p[2], 16))
    pe = exe.read_bytes()

    def at(va, n):
        name = ".data" if va >= secs[".data"][0] else ".text"
        vma, off, _ = secs[name]
        return pe[off + va - vma: off + va - vma + n]

    def span(sym):
        lo = nm[sym]
        return lo, min(v for v in nm.values() if v > lo)

    region_vas = [(nm["_" + n], nm["_" + n] + s) for n, _, s, _ in REGIONS]
    # linked regions must equal the original bytes with the DGROUP operands and
    # the four cascade call displacements re-pointed, and nothing else
    dgva = nm["_gwre_dgroup_image"]
    unexplained = {}
    for name, entry, size, _ in REGIONS:
        want = bytearray(flat[entry:entry + size])
        for f in le["fixups"]:
            if entry <= f["source_addr"] < entry + size:
                o = f["source_addr"] - entry
                want[o:o + 4] = struct.pack("<I", (dgva + f["target_off"]) & 0xFFFFFFFF)
        for rn, site, dn in INTERNAL_EDGES:
            if rn == name:
                o = site - entry
                rel = nm["_" + dn] - (nm["_" + name] + o + 5)
                want[o + 1:o + 5] = struct.pack("<i", rel)
        got = at(nm["_" + name], size)
        if got != bytes(want):
            first = next(i for i in range(size) if got[i] != want[i])
            unexplained[name] = f"first differing byte at +{first:#x}"

    targets = {"armA_original": nm["_gwmg_call_asm"],
               "armB_replacement": nm["_gw_production_selector"],
               "nc1_neutralized": nm["_gwmg_call_neutralized"]}
    mcalls = decode_calls(tools, exe, *span("_main"))
    problems, sites = analyze_arms(mcalls, targets, region_vas)
    if unexplained:
        problems.append(f"linked regions differ from the original bytes: {unexplained}")
    # neither the replacement nor its faulty twin may call into any region
    sel_calls = decode_calls(tools, exe, *span("_gw_production_selector"))
    sel_direct = [(hex(a), hex(t)) for a, _, t in sel_calls
                  if any(lo <= t < hi for lo, hi in region_vas)]
    if sel_direct:
        problems.append(f"replacement calls original code directly: {sel_direct}")
    flt_direct = [t for _, _, t in decode_calls(tools, exe, *span("_gw_selector_fault"))
                  if any(lo <= t < hi for lo, hi in region_vas)]
    if flt_direct:
        problems.append("faulty twin calls original code directly")
    # the thunk reaches the selector region; the commit boundary reaches 76a50
    if nm["_gwmg_sel_asm"] not in [t for _, op, t in decode_calls(tools, exe, *span("_gwmg_call_asm"))
                                   if op == 0xE8]:
        problems.append("original thunk does not call the selector region")
    if nm["_gwmg_76a50"] not in [t for _, _, t in decode_calls(tools, exe, *span("_gwmg_commit_asm"))]:
        problems.append("commit boundary does not call the shared commit routine")
    sig = flat[0x2B990:0x2B990 + 16]
    t_vma, t_off, t_size = secs[".text"]
    text = pe[t_off:t_off + t_size]
    occ = text.count(sig)
    if occ != 1:
        problems.append(f"original selector signature occurs {occ} times in .text (expected 1)")
    return {
        "exe_sha256": sha256_bytes(pe),
        "main_calls": {k: [hex(m) for m in v] for k, v in sites.items()},
        "arm_a_route": "main -> _gwmg_call_asm -> _gwmg_sel_asm (original bytes)",
        "arm_b_route": "main -> _gw_production_selector (selector.c); its body has "
                       f"{len(sel_calls)} direct call/jmp instructions and none targets an original "
                       "region; it reaches the shared commit routine only through the "
                       "callback gwmg_commit_asm -> _gwmg_76a50",
        "replacement_inside_any_region": any(lo <= nm["_gw_production_selector"] < hi
                                             for lo, hi in region_vas),
        "original_signature_occurrences_in_text": occ,
        "problems": problems,
        "accepted": not problems,
    }


# ------------------------------------------------------- run and evaluation ----

def parse_output(text):
    res = {"classes": {}, "diffs": [], "preds": {}, "faults": {}, "tie_score": None,
           "tie_line": None, "summary": {}, "arm_b": None}
    for line in text.splitlines():
        k, _, rest = line.partition(" ")
        kv = dict(t.split("=", 1) for t in rest.split() if "=" in t)
        if k == "HARNESS":
            res["arm_b"] = kv.get("arm_b")
        elif k == "CLASS":
            name = rest.split()[0]
            res["classes"][name] = {a: int(b) for a, b in
                                    (t.split("=") for t in rest.split()[1:])}
        elif k == "DIFF":
            res["diffs"].append(kv)
        elif k == "PRED":
            res["preds"][rest.split()[0]] = {a: int(b) for a, b in
                                             (t.split("=") for t in rest.split()[1:])}
        elif k == "FAULT":
            res["faults"][rest.split()[0]] = kv
        elif k == "TIESCORE":
            res["tie_score"] = {a: int(b) for a, b in kv.items()}
        elif k == "TIE":
            res["tie_line"] = kv
        elif k == "SUMMARY":
            res["summary"] = {a: int(b) for a, b in kv.items()}
    return res


def run_exe(tools, exe, out, tag):
    h0 = sha256_bytes(exe.read_bytes())
    r = tools.run([str(exe)])
    need(r.returncode == 0, f"{exe.name} exited {r.returncode}: {r.stderr[-300:]}")
    need(sha256_bytes(exe.read_bytes()) == h0, "executable changed during the run")
    (out / f"{tag}_stdout.txt").write_text(r.stdout, encoding="utf-8")
    return h0, r.stdout


def judge(parsed, gate):
    """The checker.  A build whose arms are not as declared is refused even
    if every output matches."""
    s = parsed["summary"]
    out = {"gate_accepted": gate["accepted"], "reasons": []}
    if not gate["accepted"]:
        out["verdict"] = "REFUSED"
        out["reasons"] = list(gate["problems"])
        out["outputs_would_match"] = s.get("ab_mismatch") == 0
        return out
    if s.get("ab_mismatch") != 0:
        out["reasons"].append(f"{s.get('ab_mismatch')} classes differ between the original and the replacement")
    if s.get("pred_fail") != 0:
        out["reasons"].append("written prediction failed")
    survivors = [k for k, v in parsed["faults"].items() if v.get("killed") != "1"]
    if survivors:
        out["reasons"].append(f"faulty variants not caught on their named class: {survivors}")
    if s.get("nc1_div") != s.get("classes"):
        out["reasons"].append("neutralised-callee control did not diverge on every class")
    if parsed["tie_score"] is None or parsed["tie_score"].get("equal") != 1:
        out["reasons"].append("the tie case is not a tie")
    if s.get("scope_viol") != 0 or s.get("pres_viol") != 0:
        out["reasons"].append("scope or preservation violation in the original")
    out["verdict"] = "FAIL" if out["reasons"] else "PASS"
    return out


def one_run(args, tools, data, out):
    out.mkdir(parents=True, exist_ok=True)
    le = parse_le(data)
    flat = le["flat"]
    rep = {"flat_sha256": sha256_bytes(flat), "flat_size": len(flat),
           "fixup_records": len(le["fixups"])}
    placement, cells = check_inputs(le, tools, out)
    rep["placement"] = placement
    rep["substituted_dwords"] = emit(le, cells, out)
    good = build(tools, out, "selector_replay", ["-DSELECTOR_REPLACEMENT=1"])
    bad = build(tools, out, "selector_both_original", ["-DARM_B_ORIGINAL=1"])
    rep["good"] = {"attribution": attribution(tools, good, le)}
    rep["both_original"] = {"attribution": attribution(tools, bad, le)}
    h, text = run_exe(tools, good, out, "replay")
    need(h == rep["good"]["attribution"]["exe_sha256"], "exe hash changed between gate and run")
    parsed = parse_output(text)
    rep["good"].update(exe_sha256=h, stdout_sha256=sha256_bytes(text.encode()),
                       parsed=parsed, judgement=judge(parsed, rep["good"]["attribution"]))
    h2, text2 = run_exe(tools, bad, out, "both_original")
    parsed2 = parse_output(text2)
    rep["both_original"].update(exe_sha256=h2, stdout_sha256=sha256_bytes(text2.encode()),
                                parsed=parsed2,
                                judgement=judge(parsed2, rep["both_original"]["attribution"]))
    (out / "results.json").write_text(json.dumps(rep, indent=1, sort_keys=True), encoding="utf-8")
    return rep


def fingerprint(rep):
    g, b = rep["good"], rep["both_original"]
    return {"flat_sha256": rep["flat_sha256"], "good_exe": g["exe_sha256"],
            "good_stdout": g["stdout_sha256"], "bad_exe": b["exe_sha256"],
            "bad_stdout": b["stdout_sha256"], "good_verdict": g["judgement"]["verdict"],
            "bad_verdict": b["judgement"]["verdict"]}


def report(rep):
    g, b = rep["good"], rep["both_original"]
    s = g["parsed"]["summary"]
    p = g["parsed"]
    L = []
    L.append(f"replacement build: gate accepted={g['attribution']['accepted']} verdict={g['judgement']['verdict']}")
    L.append(f"  classes attempted={s['classes']} compared={s['classes']} omitted={s['omitted']} "
             f"arm A vs B mismatched={s['ab_mismatch']}; runs={s['runs']} comparisons={s['compared']}")
    L.append(f"  predictions {s['pred_n']} checked, failed={s['pred_fail']}; "
             f"faulty variants caught={s['faults_killed']}/8; neutralised-callee diverged={s['nc1_div']}/{s['classes']}")
    ts = p["tie_score"]
    L.append(f"  tie case: scores {ts['s4']} vs {ts['s5']}; K_TIE original ret={p['classes']['K_TIE']['retA']} "
             f"replacement ret={p['classes']['K_TIE']['retB']} match={p['classes']['K_TIE']['match']}")
    for d in p["diffs"]:
        if d["arm"].startswith("P"):
            L.append("  fault " + " ".join(f"{k}={v}" for k, v in d.items()))
    L.append(f"both-original build: gate accepted={b['attribution']['accepted']} "
             f"verdict={b['judgement']['verdict']} outputs_would_match={b['judgement'].get('outputs_would_match')}")
    for r in b["judgement"]["reasons"]:
        L.append("  refusal: " + r)
    return "\n".join(L)


def prepare_out(path):
    """Check --out before any work: outside the checkout, a folder, creatable and writable."""
    try:
        out_root = Path(path).resolve()
    except OSError as exc:
        raise Refused(f"--out {path} is not a usable path: {exc.strerror or exc}") from None
    need(not out_root.is_relative_to(CHECKOUT),
         f"--out must be outside the checkout {CHECKOUT} (it holds generated original code)")
    need(not out_root.exists() or out_root.is_dir(),
         f"--out {out_root} exists and is not a folder; choose a folder path")
    try:
        out_root.mkdir(parents=True, exist_ok=True)
        probe = out_root / ".write_probe"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as exc:
        raise Refused(f"cannot create or write --out {out_root}: {exc.strerror or exc}. "
                      "Choose a writable folder outside the checkout.") from None
    return out_root


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exe", type=Path, required=True, help="the v1.1 patched executable")
    ap.add_argument("--expect-sha256", default=PINNED_SHA256)
    ap.add_argument("--toolchain", type=Path, required=True,
                    help="folder with a 32-bit gcc.exe, as.exe, nm.exe and objdump.exe")
    ap.add_argument("--out", type=Path, required=True,
                    help="output folder outside this checkout (holds generated original code)")
    ap.add_argument("--runs", type=int, default=2, help="fresh rebuilds to compare")
    args = ap.parse_args()
    try:
        out_root = prepare_out(args.out)
        try:
            data = args.exe.read_bytes()
        except OSError as exc:
            raise Refused(f"cannot read --exe {args.exe}: {exc.strerror or exc}") from None
        need(sha256_bytes(data) == args.expect_sha256,
             f"--exe SHA-256 {sha256_bytes(data)} does not match {args.expect_sha256}")
        tools = Tools(args.toolchain)
        print("toolchain:", tools.version)
        reps = []
        for i in range(1, args.runs + 1):
            print(f"== fresh run {i} ==")
            reps.append(one_run(args, tools, data, out_root / f"run{i}"))
            print(report(reps[-1]))
        fps = [fingerprint(r) for r in reps]
        same = all(f == fps[0] for f in fps)
        print("two-run comparison:", "IDENTICAL" if same else "DIFFERENT")
        (out_root / "summary.json").write_text(
            json.dumps({"toolchain": tools.version, "exe_sha256": args.expect_sha256,
                        "runs": fps, "identical": same}, indent=1), encoding="utf-8")
        ok = same and all(r["good"]["judgement"]["verdict"] == "PASS" and
                          r["both_original"]["judgement"]["verdict"] == "REFUSED" for r in reps)
        print("overall:", "PASS" if ok else "NOT PASSED")
        return 0 if ok else 1
    except Refused as e:
        print(f"REFUSED: {e}")
        return 2
    except OSError as exc:
        print(f"REFUSED: cannot write under --out {args.out}: {exc.strerror or exc} ({exc.filename})")
        return 2

THUNKS_S = """
    .globl _gwmg_call_asm
_gwmg_call_asm:
    push %ebx
    push %esi
    push %edi
    push %ebp
    mov _gwmg_arg_eax, %eax
    mov _gwmg_arg_ebx, %ebx
    movzbl _gwmg_arg_dl, %edx
    mov %ebx, _gwmg_cap_ebx_before
    mov %esi, _gwmg_cap_esi_before
    mov %edi, _gwmg_cap_edi_before
    mov %ebp, _gwmg_cap_ebp_before
    mov %edx, _gwmg_cap_edx_before
    mov %ecx, _gwmg_cap_ecx_before
    mov %esp, _gwmg_cap_esp_before
    call _gwmg_sel_asm
    mov %esp, _gwmg_cap_esp_after
    mov %eax, _gwmg_cap_eax
    mov %edx, _gwmg_cap_edx
    mov %ecx, _gwmg_cap_ecx
    mov %ebx, _gwmg_cap_ebx
    mov %esi, _gwmg_cap_esi
    mov %edi, _gwmg_cap_edi
    mov %ebp, _gwmg_cap_ebp
    pop %ebp
    pop %edi
    pop %esi
    pop %ebx
    ret

    .globl _gwmg_call_neutralized
_gwmg_call_neutralized:
    push %ebx
    push %esi
    push %edi
    push %ebp
    mov _gwmg_arg_eax, %eax
    mov _gwmg_arg_ebx, %ebx
    movzbl _gwmg_arg_dl, %edx
    mov %ebx, _gwmg_cap_ebx_before
    mov %esi, _gwmg_cap_esi_before
    mov %edi, _gwmg_cap_edi_before
    mov %ebp, _gwmg_cap_ebp_before
    mov %edx, _gwmg_cap_edx_before
    mov %ecx, _gwmg_cap_ecx_before
    mov %esp, _gwmg_cap_esp_before
    mov $0xdeadbeef, %eax
    call _gwmg_ret_trap
    mov %esp, _gwmg_cap_esp_after
    mov %eax, _gwmg_cap_eax
    mov %edx, _gwmg_cap_edx
    mov %ecx, _gwmg_cap_ecx
    mov %ebx, _gwmg_cap_ebx
    mov %esi, _gwmg_cap_esi
    mov %edi, _gwmg_cap_edi
    mov %ebp, _gwmg_cap_ebp
    pop %ebp
    pop %edi
    pop %esi
    pop %ebx
    ret

    .globl _gwmg_commit_asm
_gwmg_commit_asm:
    push %ebx
    mov 0x8(%esp), %eax
    mov 0xc(%esp), %edx
    call _gwmg_76a50
    pop %ebx
    ret

    .globl _gwmg_ret_trap
_gwmg_ret_trap:
    ret
"""

CELLS_S = """
    .data
    .align 4
    .globl _gwmg_arg_eax
    .globl _gwmg_arg_ebx
    .globl _gwmg_arg_dl
    .globl _gwmg_cap_eax
    .globl _gwmg_cap_edx
    .globl _gwmg_cap_ecx
    .globl _gwmg_cap_ebx
    .globl _gwmg_cap_esi
    .globl _gwmg_cap_edi
    .globl _gwmg_cap_ebp
    .globl _gwmg_cap_ebx_before
    .globl _gwmg_cap_esi_before
    .globl _gwmg_cap_edi_before
    .globl _gwmg_cap_ebp_before
    .globl _gwmg_cap_edx_before
    .globl _gwmg_cap_ecx_before
    .globl _gwmg_cap_esp_before
    .globl _gwmg_cap_esp_after
_gwmg_arg_eax: .long 0
_gwmg_arg_ebx: .long 0
_gwmg_arg_dl: .long 0
_gwmg_cap_eax: .long 0
_gwmg_cap_edx: .long 0
_gwmg_cap_ecx: .long 0
_gwmg_cap_ebx: .long 0
_gwmg_cap_esi: .long 0
_gwmg_cap_edi: .long 0
_gwmg_cap_ebp: .long 0
_gwmg_cap_ebx_before: .long 0
_gwmg_cap_esi_before: .long 0
_gwmg_cap_edi_before: .long 0
_gwmg_cap_ebp_before: .long 0
_gwmg_cap_edx_before: .long 0
_gwmg_cap_ecx_before: .long 0
_gwmg_cap_esp_before: .long 0
_gwmg_cap_esp_after: .long 0
"""


if __name__ == "__main__":
    raise SystemExit(main())
