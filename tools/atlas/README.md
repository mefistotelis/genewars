# GeneWars Atlas

Take a symbol from a MAP file and check what its address actually means. Atlas reads the July Beta2 and patched November 1996 v1.1 executables locally. It shows which file supplied a name and which locations refer to an address through LE relocations. It never runs the game or edits the MAP.

## Try a wrong answer first

From this directory, run the following commands with Python 3.13. The examples use `python` for your interpreter. No downloads, model, game files or compiler are needed for this step.

```sh
python -B -m atlas demo
python -B -m unittest discover -s tests
```

The demo invents two labels for the same address. Both survive. A second build puts the same spelling at a different address. A memory-only location has no file byte. The last row of the first table claims the right number in the wrong object. Look for `expected_rejection` at line 5. The tests skip two real-file cases until you supply the executables.

## Try a question of your own

Follow [Reproduce a result](REPRODUCE.md) to build an index from your files. Try one of these questions.

| Question | Command after indexing |
|---|---|
| What do these notes say about a claim? | `python -B -m atlas notes --query LbSpriteDraw_` (lexical, no index; each hit shows path, revision and status such as `withdrawn`; vector search is optional and not shipped) |
| Which v1.1 regions might a v1.0 region have split or merged into? | `python -B -m atlas similar --build v10 --va 0x3ff40` (stored results, threshold 0.90; output is a candidate, never an identity; see [examples/similarity](examples/similarity/README.md)) |
| Where did this spelling come from? | `python -B -m atlas find --index local.atlas.json --name ser_start_` |
| Does an address have a backing byte? | `python -B -m atlas at --index local.atlas.json --build gw.v11 --va 0x19CA6C` |
| Which MAP lines require attention? | `python -B -m atlas audit --index local.atlas.json` |
| What files and reader version did I use? | `python -B -m atlas info --index local.atlas.json` |

Replace the query with any exact spelling or address. Keep original case. Quote Watcom names containing dollar signs in your shell. A successful query may report zero matches, several candidates or a rejected row. The exit status says whether the query ran. It never certifies a name.

## What the evidence means

- **Embedded** means the record came from Beta2's debug stream. The supported public kind is 4. Other kinds and end markers are visible and labelled separately. A public address by itself cannot establish a function boundary.
- **MAP assertion** means a user-supplied helpers row fits its declared v1.1 object under the pre-based convention. This checks the coordinate. The historical name can still be wrong.
- **Relocation** means the executable loader has a fixup record whose source or target starts at this address. Records can repeat at page boundaries. An empty result says nothing about ordinary direct calls.
- **Unresolved** means the two builds have separate observations. Equal spelling or matching numbers do not prove the same implementation survived optimisation.

The [AI review guide](ai/README.md) shows how to give a person or model a small investigation and check its answer. See [sources and scope](SOURCES.md) for the supported files, attribution and limits.

This optional research snapshot has no connection to the game build. It comes with no ongoing support commitment.
