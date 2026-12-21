# When a plausible sprite name lost its support

<!-- status: withdrawn -->

A [closed proposal](https://github.com/mefistotelis/genewars-re-helpers/pull/2) placed `LbSpriteDraw_` at v1.1 address `0xD582C`. It cited a plausible extent, nearby code and matching bytes. A later review found that the anchor used to predict the address lacked an independent naming source. We withdrew the placement.

[The helpers MAP](https://github.com/mefistotelis/genewars-re-helpers/blob/a85d5c517b524aa4906a720330ed1435bf8b65cf/symbols/gw-genewars-1_1-nov_1996.map#L383) subsequently used `0xA3C00`. These are competing historical claims. A lost justification for one address cannot establish the other.

## Reproduce the part that is observable

After [building your index](../REPRODUCE.md), run these queries.

```sh
python -B -m atlas find --index local.atlas.json --name LbSpriteDraw_
python -B -m atlas at --index local.atlas.json --build gw.v11 --va 0xD582C
python -B -m atlas at --index local.atlas.json --build gw.v11 --va 0xA3C00
```

Check the MAP digest and the file position of each location. Both numbers can be inside executable storage. An older MAP can have neither name. A MAP line proves what its author recorded. It cannot independently verify its own placement.

Try `python -B -m atlas demo`. The synthetic `Origin` and `Rival` both fit. The wrong object fails even though the number is identical. This is the difference between a test that can rule something out and one that cannot decide between two plausible alternatives.

A stronger investigation would independently check what each routine reads and writes, how callers supply arguments and whether a wrapper explains the difference. The reader does not establish either retail name. Leave the MAP unchanged until the missing evidence is available.
