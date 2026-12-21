# Production selector comparison

Status: REVIEW_REQUIRED. Authority: NONE.

This example compares one routine in the v1.1 patched `GW.EXE`, the 634-byte production selector at flat `0x2B990`, with a C replacement. It runs transplanted original instruction regions, with DGROUP references and four call displacements repointed (it verifies that these are the only changes), and the C function on identical starting state and compares the return value and every byte of the `0xA8C50`-byte data area. It also shows that the check can fail: a reversed tie rule is caught, and a build in which both sides run the original is refused.

It does not show that the game runs this C code. Nothing here is connected to the engine. The caller's name is not established and nothing here infers one.

## Files

| File | Purpose |
|---|---|
| `reproduce.py` | Verifies the executable, rebuilds everything from it, checks which code each arm calls in the linked program, runs and judges. Standard library only. |
| `selector.c` | The replacement, and a twin with the eight named faults. The replacement is a copy of an earlier private port, so it is the code under test and not an independent oracle. |
| `harness.c` | Seeds 29 synthetic classes, runs each arm, compares, prints the results. The class seeding is carried over from an earlier harness that is not part of this example. |
| `tests/test_selector.py` | Unit tests for the checker, the image decoder, and build tests that need the toolchain. |

## Inputs

- `--exe`: the v1.1 patched executable, `bin/gw-genewars-1_1-nov_1996.exe` in genewars-re-helpers. Its SHA-256 must be `2a0a51a5a8170cb7555cc0a745c08ed371c1500503d5cec08d77190d39822a3f` or the script stops.
- `--toolchain`: a folder holding 32-bit `gcc.exe`, `as.exe`, `nm.exe` and `objdump.exe`. It was run with MSYS2 MinGW 32-bit, gcc 15.2.0 (`C:/msys64/mingw32/bin`). The script stops if gcc is not a 32-bit target.
- No other research or game data is read. The compiler and runtime files and the shipped C sources are read as needed. The flat image, fixups and DGROUP image are decoded from the executable. Five historical region extents are supplied constants, checked by linear decoding and terminal ret. Boundaries are not independently rediscovered. No `unpacked/` file, corpus index, MAIN.MAP or save file is used.

## Run

Run from the checkout root. `python` stands for your Python 3 interpreter.

```sh
python -B tools/atlas/examples/selector/reproduce.py --exe bin/gw-genewars-1_1-nov_1996.exe --toolchain C:/msys64/mingw32/bin --out OUTSIDE_CHECKOUT/selector
```

It performs two complete rebuilds (`--runs 2`) and compares them. `--exe` and `--out` are required. `--out` must be a folder outside this checkout. This avoids accidental inclusion here. It does not stop anyone committing or copying the generated output elsewhere. That folder holds generated assembler containing original code, and executables. Do not share it. A full run takes under two minutes.

With the default `--runs 2`, exit code 0 means both rebuilds passed, the both-original builds were refused, and the recorded fingerprints matched. The fingerprint covers the flat image, linked executable and stdout hashes plus the verdicts. It does not compare every intermediate byte. With `--runs 1` the comparison is vacuous.

## Tests

From the checkout root:

```sh
python -B -m unittest discover -s tools/atlas/examples/selector/tests
```

Set `GW_SELECTOR_EXE` to the pinned executable. Tests that need it, or the toolchain, are skipped if either is missing. Set `GW_SELECTOR_TOOLCHAIN` for a different toolchain folder. Build tests write under `GW_SELECTOR_OUT` (default `gw_selector` in the system temporary folder, outside the checkout) and take about a minute.

## Limits

- Both arms share the four original routines the selector reaches after a choice is made (`0x76A50`, `0x682E0`, `0x368B0`, `0x36560`), plus the starting data. A mistake in them cannot show up as a difference.
- Which code runs in each arm is read from the linked program's call instructions. It is not observed while running.
- The 29 classes are synthetic. The harness reads no save data.

**Attribution.** AI coding assistants (Anthropic Claude through Claude Code, and OpenAI Codex) drafted this example and its tests under the contributor's direction. The contributor reproduced the results above and reviewed the code. Commits carry no AI co-author trailers. This note is the attribution instead.
