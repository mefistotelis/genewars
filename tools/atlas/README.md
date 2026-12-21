# GeneWars Atlas

Take a symbol from a MAP file and check what its address actually means. Atlas reads the July Beta2 and patched November 1996 v1.1 executables locally. It shows which file supplied a name and which locations refer to an address through LE relocations. It never runs the game or edits the MAP.

## Try a wrong answer first

From this directory, run the following commands with Python 3.13. The examples use `python` for your interpreter. No downloads, model, game files or compiler are needed for this step.

```sh
python -B -m atlas demo
python -B -m unittest discover -s tests
```

The demo invents two labels for the same address. Both survive. A second build puts the same spelling at a different address. A memory-only location has no file byte. The last row of the first table claims the right number in the wrong object. Look for `expected_rejection` at line 5. Five tests skip until you supply real files. `ATLAS_BETA` and `ATLAS_V11` enable two of them. `ATLAS_BIN` (a helpers `bin/` folder with the supported builds) enables the other three.

## Try a question of your own

Follow [Reproduce a result](REPRODUCE.md) to build an index from your files. Try one of these questions.

| Question | Command after indexing |
|---|---|
| What do these notes say about a claim? | `python -B -m atlas notes --query LbSpriteDraw_` (lexical, no index; each hit shows path, a content fingerprint, an optional Git revision (null outside a git checkout, so null in archives) and a section-local status such as `withdrawn`; a default `public` status certifies nothing and does not override a withdrawal in another section of the same file; vector search is optional and not shipped) |
| Which v1.1 regions might a v1.0 region have split or merged into? | `python -B -m atlas similar --build v10 --va 0x3ff40` (stored results, threshold 0.90; output is a candidate, never an identity; see [examples/similarity](examples/similarity/README.md)) |
| Which stored candidates exist in other builds for the code at this address? | `python -B -m atlas similar --build gw.v11 --va 0x10074` (or `--obj 1 --offset 0x74`, or `--id er2/gw.v11/1/00000060`; stored GX neighbour lists, see below) |
| Where did this spelling come from? | `python -B -m atlas find --index local.atlas.json --name ser_start_` |
| Does an address have a backing byte? | `python -B -m atlas at --index local.atlas.json --build gw.v11 --va 0x19CA6C` |
| Which MAP lines require attention? | `python -B -m atlas audit --index local.atlas.json` |
| What files and reader version did I use? | `python -B -m atlas info --index local.atlas.json` |

Replace the query with any exact spelling or address. Keep original case. Quote Watcom names containing dollar signs in your shell. A successful query may report zero matches, several candidates or a rejected row. The exit status says whether the query ran. It never certifies a name.

## What `atlas similar` can and cannot do

Status `REVIEW_REQUIRED` (2026-12-21). Release clearance of the data is the operator's decision and has not been given. The licence and derived-data audit is not complete.

It is a lookup in stored results, not a search. It never rescores, embeds, tokenises code or opens an executable. Every hit is a **candidate (LEAD, authority NONE, not an identity)**. No name is carried across and nothing here is a match.

- **Split/merge mode** (`--source split-merge`, the default for `--build v10` or `v11`): the shipped 31-row v1.0 to v1.1 extract, exact region starts only. Unchanged.
- **GX mode** (`--source gx`, the default for the other build keys, or when `--id` or `--obj` is given): the stored top-10 cross-build neighbours of 21,790 code units in all seven builds, 217,900 edges in `data/similar/` (about 1.6 MB, gzip JSON Lines, stdlib only). Query any address inside a unit (`--build B --va 0x...`), an object-relative position (`--build B --obj N --offset 0x...`) or a unit id (`--id er2/gw.v11/1/00000060`).
- **Build keys** are the Atlas keys `gw.j gw.demo1 gw.v10 gw.demo2 gw.v11 s.j s.v11`. The GX names `gw.d1`, `gw.d2` and `s.r` are accepted and mapped to `gw.demo1`, `gw.demo2` and `s.v11`. GX `s.r` is the S retail blob, the same bytes as `s.v11` (and the S 1.0 file). Each hit names the Atlas key, the GX key and the pinned sha256.
- **Three outcomes, never merged:** `not_indexed` (build not covered, address outside every object or inside no stored unit, or unknown id; this says nothing about the code there, because completeness is UNKNOWN), `indexed_no_candidates` (a stored unit with zero stored neighbours; none exist in the shipped data) and `candidates`.
- **Ambiguity stays visible:** if an address is inside more than one unit (overlaps exist), every unit is returned and none is chosen. A unit with several spans returns all of them. Equal cosines are listed as `ties` and each candidate names the ranks it ties with; tie order carries no meaning.
- Every hit carries `rank`, `cosine`, `size_ratio`, `call_jaccard`, `shared_constants`, `exact_text`, the candidate's build identity, object, spans and addresses, and provenance (dataset sha256, generator rule `gx-neighbours-1`, the generation method, the embedding model and its licence status, source file hashes).
- **Limits:** the neighbours come from embeddings of masked, heuristic and possibly truncated (2,400 characters) listing text. About three in four unit texts duplicate another, so ties are common. The unit set is incomplete in an unknown way. The run is frozen at 2026-11-10 and is not recomputed. The data files are checked against `MANIFEST.json` on every query; a changed file stops the command.
- **Not offered:** embeddings, vectors, new embeddings of code you supply, vector search and portable vector RAG. They stay deferred (operator, 2026-12-21). The data holds no instruction bytes, mnemonics, listing text or masked text.
- **How the data was made** (also in `MANIFEST.json`): a frozen run of 2026-11-10. Each code unit was listed as masked disassembly text (rule `gx-texts-1`: offsets and instruction bytes dropped, addresses and branch targets replaced by placeholders, at most 2,400 characters). The texts were embedded, the vectors L2-normalised, and each unit's ten most similar units in the other builds kept by cosine. Corroboration fields: `exact_text` (the two masked texts are identical), `size_ratio` (query span bytes divided by candidate span bytes), `call_jaccard` (overlap of numeric direct call operands; null if both sets are empty) and `shared_constants` (count of shared numeric operand tokens). They are lexical, not relocated-target equivalence.
- **Model:** `maternion/nemotron-3.5-embed:8b` (Q4_K_M; Ollama digest `63bc01b981da0e235c5000ff58c8ea807d270ce57cb3aa4a536123b932cae5b2`), a repackaging of NVIDIA Nemotron-3.5-Embed-8B. The model card states the licence OpenMDW-1.1 (fetched 2026-12-21; the full licence text has not been reviewed by the author). The package holds no weights and no vectors, only scores.
- **Regeneration: not supported externally (private exporter and inputs).** The exporter, generator and source listings are not part of this repository. The data files are frozen and checked against `MANIFEST.json`; their revisions are kept in an internal provenance record that is not shipped.

## What the evidence means

- **Embedded** means the record came from Beta2's debug stream. The supported public kind is 4. Other kinds and end markers are visible and labelled separately. A public address by itself cannot establish a function boundary.
- **MAP assertion** means a user-supplied helpers row fits its declared v1.1 object under the pre-based convention. This checks the coordinate. The historical name can still be wrong.
- **Relocation** means the executable loader has a fixup record whose source or target starts at this address. Records can repeat at page boundaries. An empty result says nothing about ordinary direct calls.
- **Unresolved** means the two builds have separate observations. Equal spelling or matching numbers do not prove the same implementation survived optimisation.

The [AI review guide](ai/README.md) shows how to give a person or model a small investigation and check its answer. See [sources and scope](SOURCES.md) for the supported files, attribution and limits.

This optional research snapshot has no connection to the game build. It comes with no ongoing support commitment.
