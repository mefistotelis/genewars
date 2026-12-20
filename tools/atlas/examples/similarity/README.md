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
