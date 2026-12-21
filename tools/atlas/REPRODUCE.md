# Reproduce a result

Run in `tools/atlas/` with a Python 3.13 interpreter. The package uses the standard library. Supply files you already have. Nothing is fetched. The two executable SHA-256 values are checked before parsing. The optional MAP is an input to investigate. Atlas records its hash and never certifies its origin.

## Inputs

All three files are in [genewars-re-helpers](https://github.com/mefistotelis/genewars-re-helpers) at commit `a85d5c517b524aa4906a720330ed1435bf8b65cf`. Atlas checks the two executable hashes. It records the MAP hash but does not require it. Any MAP can be investigated. The expected results below are for this exact MAP.

| Path in that commit | Git blob | SHA-256 |
|---|---|---|
| `bin/gw-genewars-beta2-jul_1996.exe` | `cfd6656daf6db4ad15db73ad5ffde99d3a205f40` | `824bcf84a6bff6f3b98ec8eb94e376b37ee55eb0a2fa1dbbb3d4a3b6f3249d1e` |
| `bin/gw-genewars-1_1-nov_1996.exe` | `d12d2894ba58072a1ed3fcc37630a3a5279ec8de` | `2a0a51a5a8170cb7555cc0a745c08ed371c1500503d5cec08d77190d39822a3f` |
| `symbols/gw-genewars-1_1-nov_1996.map` (82,949 bytes, LF line endings) | `ea52cdc77d7b7d2b757f022eb90eace496790bff` | `cef26954169367e40a76d02d5589fdff4ff8a19327fbccaeb89321fcb3f6f22a` |

A Windows checkout with `core.autocrlf=true` writes the MAP with CRLF line endings. That copy has a different SHA-256 but the same Git blob. Check the MAP with `git rev-parse HEAD:symbols/gw-genewars-1_1-nov_1996.map` or fetch it with `git show` to keep the LF bytes. Atlas reads both forms the same way. Only the recorded `inputs.map` hash differs.

### Get the pinned MAP and check it

These commands work in any shell and keep the LF bytes. They need Git and Python.

```
git clone -c core.autocrlf=false https://github.com/mefistotelis/genewars-re-helpers
cd genewars-re-helpers
git checkout a85d5c517b524aa4906a720330ed1435bf8b65cf
git rev-parse HEAD:symbols/gw-genewars-1_1-nov_1996.map
python -c "import hashlib,sys; b=open(sys.argv[1],'rb').read(); print(len(b), hashlib.sha256(b).hexdigest())" symbols/gw-genewars-1_1-nov_1996.map
```

The `rev-parse` line must print `ea52cdc77d7b7d2b757f022eb90eace496790bff`. The last line must print `82949 cef26954169367e40a76d02d5589fdff4ff8a19327fbccaeb89321fcb3f6f22a`. If the blob matches but the size is 85,218, the file was written with CRLF line endings. Atlas gives the same results, but the recorded hash differs. Check the two executables in `bin/` the same way against the table above. Pass `symbols/gw-genewars-1_1-nov_1996.map` to `--map`. Do not use a MAP from another commit: the first upstream version (74,424 bytes, 2,014 rows) gives a different digest.

## Build a private index

Replace the three example paths. Leave out `--map` and its argument for an executable-only run.

```sh
python -B -m atlas build --beta "/path/to/gw-genewars-beta2-jul_1996.exe" --v11 "/path/to/gw-genewars-1_1-nov_1996.exe" --map "/path/to/gw-genewars-1_1-nov_1996.map" --out local.atlas.json
```

The index stores absolute paths, symbol text and derived evidence. Keep it private. Use only indexes you built. The checksum detects accidental changes, not forgery. Queries reread and hash the inputs. A moved or edited file or changed reader requires a new index. Use a new output filename. The reader refuses to replace existing files.

The two pinned files should produce these observations. Relocation counts include repeated records. The v1.1 row count depends on your MAP.

| Build | Embedded public records | LE relocation records |
|---|---:|---:|
| `gw.j` | 4,406 including unsupported kinds | 25,830 |
| `gw.v11` | No embedded names read | 25,204 |

With the MAP above, the v1.1 build reports 2,257 rows, `logical_sha256` `e46abce0fdb37d9f542cd3e63b7ceb4d34bdcee488cc3eba0fbfd430666d1077` and three `map_issues`. Compare `logical_sha256` from the build summary, not the outer `digest` field of the saved index. A CRLF copy of the same MAP gives the same digest. The earlier upstream MAP (74,424 bytes, 2,014 rows) is a different file and gives a different digest. Lines 1080–1082 give segment 2 with small offsets that the reader rejects as pre-based addresses. This shows a convention difference to test. It does not show an error in the MAP.

Build a second index with identical inputs. Compare `logical_sha256` for the decoded image rows and check the reported file hashes separately. The logical digest omits paths and malformed MAP lines. Review `map_issues` as well.

## Follow one reference

```sh
python -B -m atlas at --index local.atlas.json --build gw.v11 --va 0x1094D
python -B -m atlas at --index local.atlas.json --build gw.v11 --file 257869
python -B -m atlas at --index local.atlas.json --build gw.v11 --segment 1 --offset 0x94D
```

All three queries should reach the same byte. Object 1 starts at virtual address `0x10000`. At offset `0x94D`, a four-byte relocation begins. The fixup record at file offset 38945 points to object 3, offset 95346. Follow it by querying `--segment 3 --offset 95346`. Look for the same record in the reverse direction.

Now try `--va 0x1094E`. The next byte is inside the relocated field. There is no record starting there. Atlas reports exact endpoints only.

## Distinguish an uncertain name from a bad address

```sh
python -B -m atlas find --index local.atlas.json --name ser_start_
python -B -m atlas at --index local.atlas.json --build gw.v11 --va 0x19CA6C
python -B -m atlas at --index local.atlas.json --build gw.v11 --segment 3 --va 0xA3C00
```

1. Beta2 has a public at object 2, offset zero. If the v1.1 MAP gives `0002:00000000`, the raw number falls outside object 2 under the reader's pre-based convention. Preserve the line and test the intended consumer before proposing any change.
2. Object 3 contains virtual address `0x19CA6C` at offset `0x9CA6C`. Expect a null file location, zero-filled storage at load time and 19 relocation records. The running value can change. Check the location without trusting any supplied label.
3. Expect exit 2. The virtual address belongs to object 1. Changing the segment to 3 contradicts it. Use `--offset` instead of `--va` only for genuinely object-relative numbers.

Commands print JSON to standard output. Address fields are decimal with selected hexadecimal equivalents. Invalid inputs produce a diagnostic on standard error and exit 2. A completed audit returns 0 even if it lists conflicts. Check the report.

## Repeat the real-file tests

Set `ATLAS_BETA` and `ATLAS_V11` to absolute executable paths in your environment. This enables two reader tests. Also set `ATLAS_BIN` to a helpers `bin/` folder holding the supported builds to enable the other three of the five skipped tests. Run `python -B -m unittest discover -s tests` again. The optional tests create private temporary outputs inside the working directory and use an invented MAP to test invalidation. They leave your own MAP untouched. You can run the tests from a writable copy of this directory alone.
