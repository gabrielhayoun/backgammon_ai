1072 games recorded, 1072 played to the end; the recorded model calls cost 84.56 dollars.

### Points per game, all opponents pooled

| Bot | Games | Won | Points per game | 95% interval |
|---|---:|---:|---:|---:|
| `td-1ply` | 488 | 383 (78%) | +1.19 | +1.04 to +1.34 |
| `td-0ply` | 340 | 251 (74%) | +1.07 | +0.87 to +1.27 |
| `pubeval` | 488 | 303 (62%) | +0.66 | +0.49 to +0.84 |
| `claude-opus-5-5` | 84 | 36 (43%) | -0.27 | -0.69 to +0.14 |
| `claude-fable-5-2` | 24 | 7 (29%) | -0.67 | -1.18 to -0.15 |
| `claude-haiku-5-5` | 276 | 61 (22%) | -0.99 | -1.17 to -0.80 |
| `claude-sonnet-5-5` | 132 | 30 (23%) | -1.10 | -1.41 to -0.79 |
| `random` | 312 | 1 (0%) | -2.61 | -2.68 to -2.54 |

### Head to head

| Pair | Games | First won | First's points per game | 95% interval |
|---|---:|---:|---:|---:|
| `claude-haiku-5-5` v `td-1ply` | 100 | 14-86 | -1.25 | -1.47 to -1.03 |
| `claude-haiku-5-5` v `pubeval` | 100 | 20-80 | -1.10 | -1.35 to -0.85 |
| `claude-haiku-5-5` v `td-0ply` | 40 | 4-36 | -1.55 | -1.91 to -1.19 |
| `claude-sonnet-5-5` v `td-1ply` | 48 | 3-45 | -1.75 | -2.02 to -1.48 |
| `claude-sonnet-5-5` v `pubeval` | 48 | 12-36 | -1.23 | -1.60 to -0.86 |
| `claude-opus-5-5` v `td-1ply` | 28 | 6-22 | -0.79 | -1.39 to -0.18 |
| `claude-opus-5-5` v `pubeval` | 28 | 12-16 | -0.36 | -0.90 to +0.19 |
| `claude-fable-5-2` v `td-1ply` | 12 | 3-9 | -1.00 | -1.76 to -0.24 |
| `claude-fable-5-2` v `pubeval` | 12 | 4-8 | -0.33 | -0.99 to +0.32 |
| `claude-haiku-5-5` v `claude-sonnet-5-5` | 20 | 14-6 | +0.70 | -0.14 to +1.54 |
| `claude-haiku-5-5` v `claude-opus-5-5` | 12 | 5-7 | +0.17 | -0.73 to +1.07 |
| `claude-sonnet-5-5` v `claude-opus-5-5` | 12 | 5-7 | +0.08 | -1.19 to +1.36 |
| `pubeval` v `random` | 100 | 99-1 | +2.48 | +2.33 to +2.63 |
| `td-0ply` v `pubeval` | 100 | 64-36 | +0.44 | +0.18 to +0.70 |
| `td-0ply` v `random` | 100 | 100-0 | +2.55 | +2.43 to +2.67 |
| `td-1ply` v `pubeval` | 100 | 72-28 | +0.63 | +0.41 to +0.85 |
| `td-1ply` v `random` | 100 | 100-0 | +2.78 | +2.70 to +2.86 |
| `td-1ply` v `td-0ply` | 100 | 49-51 | -0.03 | -0.26 to +0.20 |
| `claude-haiku-5-5` v `random` | 4 | 4-0 | +2.25 | +1.76 to +2.74 |
| `claude-opus-5-5` v `random` | 4 | 4-0 | +3.00 | +3.00 to +3.00 |
| `claude-sonnet-5-5` v `random` | 4 | 4-0 | +2.75 | +2.26 to +3.24 |

### Against the benchmarks

| Model | v `td-1ply` | v `td-0ply` | v `pubeval` | v `random` | Pooled v `td-1ply` and `pubeval` |
|---|---:|---:|---:|---:|---:|
| `claude-opus-5-5` | -0.79 (-1.39 to -0.18), 28 games |  | -0.36 (-0.90 to +0.19), 28 games | +3.00 (+3.00 to +3.00), 4 games | **-0.57** (-0.98 to -0.16), 56 games |
| `claude-fable-5-2` | -1.00 (-1.76 to -0.24), 12 games |  | -0.33 (-0.99 to +0.32), 12 games |  | **-0.67** (-1.18 to -0.15), 24 games |
| `claude-haiku-5-5` | -1.25 (-1.47 to -1.03), 100 games | -1.55 (-1.91 to -1.19), 40 games | -1.10 (-1.35 to -0.85), 100 games | +2.25 (+1.76 to +2.74), 4 games | **-1.18** (-1.34 to -1.01), 200 games |
| `claude-sonnet-5-5` | -1.75 (-2.02 to -1.48), 48 games |  | -1.23 (-1.60 to -0.86), 48 games | +2.75 (+2.26 to +3.24), 4 games | **-1.49** (-1.73 to -1.25), 96 games |

### Cost and latency

| Model | Calls per game | Output tokens per call | Fallbacks | Total, $ | Per game, $ | Per game won, $ | Mean s | Median s | 90th pct s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude-haiku-5-5` | 24.5 | 957 | 0 (0%) | 3.607 | 0.0131 | 0.0591 | 5.6 | 5.3 | 8.4 |
| `claude-sonnet-5-5` | 31.0 | 404 | 4 (0%) | 21.254 | 0.1610 | 0.7085 | 4.6 | 4.7 | 8.7 |
| `claude-opus-5-5` | 26.1 | 784 | 0 (0%) | 39.307 | 0.4679 | 1.0919 | 12.2 | 11.4 | 18.8 |
| `claude-fable-5-2` | 26.8 | 693 | 0 (0%) | 20.393 | 0.8497 | 2.9133 | 12.2 | 11.7 | 19.4 |
