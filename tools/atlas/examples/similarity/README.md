# Similarity candidates (v1.0 to v1.1)
<!-- status: review_required -->

`split_merge.csv` is an extract of the stored v1.0 to v1.1 region table: the 31 rows whose rule is
`R_SPLIT` or `R_MERGE`, first eight columns. Source table sha256
`6c054be6a3fb99db825e56a4ea0005486901c98126f90d70355e3a4a93ed15b5` (research checkout, not shipped).
Addresses are offsets inside LE object 1.

Method: the rule compared generalised instruction tokens (immediates and addresses masked) between one
region and 2-4 adjacent regions with a sequence ratio threshold of 0.90. The threshold is a selection rule,
not a probability that a developer split or merged a function.

```powershell
& $PY -B -m atlas similar --build v10 --va 0x3ff40
```

Every result is a candidate, never an identity. The tests cover the two plan leads (`0x66240/0x66300/0x66360`
to `0x51710`, `0x3FF40` to `0x2D220/0x2D460`), a failed alternative (reading `0x2D460` as a standalone match),
a boundary-shift control (a moved start returns nothing) and a dropped link (the name no longer carries).
Not answered here: whether callers can still enter the second and third pieces separately. That needs the
listings and callers. Results need their own D-n and evidence-rule decision before anyone calls them findings.

## What `atlas similar` can and cannot do (checked 2026-12-20)

It is a lookup, not a search. It reads the shipped 31-row extract (or any CSV passed with `--table` that has the
same columns) and returns the stored partners for one exact region start in one build. It never rescores,
tokenises code, opens an executable or builds an index.

- Query a stored start (`--build v10 --va 0x3ff40`): returns the one-to-many group, `consistent` true.
- Query any other address (`--build v10 --va 0x12345`, or `0x3ff44`, one byte off a stored start): returns
  `candidates: []`, shape `none`. That means only "not in this extract". It does not mean no similar function exists.
- It covers v1.0 to v1.1 split and merge rows only. One-to-one matches and other rule classes are not in the extract.
- Arbitrary candidate search over any address or function is not implemented. It needs the private region table and
  the token comparison, which are not shipped.

Update 2026-12-21 (`REVIEW_REQUIRED`): the points above describe the split/merge mode (`--source split-merge`),
which is unchanged. A second mode, `--source gx`, looks up the stored GX neighbour lists for any address inside a
stored unit in all seven builds, by id, or by object and offset. See the "What `atlas similar` can and cannot do"
section in the [Atlas README](../../README.md) and the [audit](../../../../docs/re/research/christmas/similar-gx-audit.md).
It is still a lookup of stored candidates, not a search that scores new code.
