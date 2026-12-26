472 games recorded, 472 played to the end; the recorded model calls cost 84.56 dollars.

### Points per game, all opponents pooled

| Bot | Games | Won | Points per game | 95% interval |
|---|---:|---:|---:|---:|
| `td-0ply` | 40 | 36 (90%) | +1.55 | +1.19 to +1.91 |
| `td-1ply` | 188 | 162 (86%) | +1.29 | +1.12 to +1.47 |
| `pubeval` | 188 | 140 (74%) | +0.97 | +0.78 to +1.17 |
| `claude-opus-5-5` | 84 | 36 (43%) | -0.27 | -0.69 to +0.14 |
| `claude-fable-5-2` | 24 | 7 (29%) | -0.67 | -1.18 to -0.15 |
| `claude-haiku-5-5` | 276 | 61 (22%) | -0.99 | -1.17 to -0.80 |
| `claude-sonnet-5-5` | 132 | 30 (23%) | -1.10 | -1.41 to -0.79 |
| `random` | 12 | 0 (0%) | -2.67 | -2.99 to -2.34 |

### Head to head

| Pair | Games | First won | First's points per game | 95% interval |
|---|---:|---:|---:|---:|
| `claude-haiku-5-5` v `random` | 4 | 4-0 | +2.25 | +1.76 to +2.74 |
| `claude-opus-5-5` v `random` | 4 | 4-0 | +3.00 | +3.00 to +3.00 |
| `claude-sonnet-5-5` v `random` | 4 | 4-0 | +2.75 | +2.26 to +3.24 |
| `claude-haiku-5-5` v `td-1ply` | 100 | 14-86 | -1.25 | -1.47 to -1.03 |
| `claude-haiku-5-5` v `pubeval` | 100 | 20-80 | -1.10 | -1.35 to -0.85 |
| `claude-haiku-5-5` v `td-0ply` | 40 | 4-36 | -1.55 | -1.91 to -1.19 |
| `claude-sonnet-5-5` v `td-1ply` | 48 | 3-45 | -1.75 | -2.02 to -1.48 |
| `claude-sonnet-5-5` v `pubeval` | 48 | 12-36 | -1.23 | -1.60 to -0.86 |
| `claude-opus-5-5` v `td-1ply` | 28 | 6-22 | -0.79 | -1.39 to -0.18 |
| `claude-opus-5-5` v `pubeval` | 28 | 12-16 | -0.36 | -0.90 to +0.19 |
| `claude-haiku-5-5` v `claude-sonnet-5-5` | 20 | 14-6 | +0.70 | -0.14 to +1.54 |
| `claude-haiku-5-5` v `claude-opus-5-5` | 12 | 5-7 | +0.17 | -0.73 to +1.07 |
| `claude-sonnet-5-5` v `claude-opus-5-5` | 12 | 5-7 | +0.08 | -1.19 to +1.36 |
| `claude-fable-5-2` v `td-1ply` | 12 | 3-9 | -1.00 | -1.76 to -0.24 |
| `claude-fable-5-2` v `pubeval` | 12 | 4-8 | -0.33 | -0.99 to +0.32 |

### Against the benchmarks

| Model | v `td-0ply` | v `td-1ply` | v `pubeval` | v `random` | Pooled v `td-1ply` and `pubeval` |
|---|---:|---:|---:|---:|---:|
| `claude-opus-5-5` |  | -0.79 (-1.39 to -0.18), 28 games | -0.36 (-0.90 to +0.19), 28 games | +3.00 (+3.00 to +3.00), 4 games | **-0.57** (-0.98 to -0.16), 56 games |
| `claude-fable-5-2` |  | -1.00 (-1.76 to -0.24), 12 games | -0.33 (-0.99 to +0.32), 12 games |  | **-0.67** (-1.18 to -0.15), 24 games |
| `claude-haiku-5-5` | -1.55 (-1.91 to -1.19), 40 games | -1.25 (-1.47 to -1.03), 100 games | -1.10 (-1.35 to -0.85), 100 games | +2.25 (+1.76 to +2.74), 4 games | **-1.18** (-1.34 to -1.01), 200 games |
| `claude-sonnet-5-5` |  | -1.75 (-2.02 to -1.48), 48 games | -1.23 (-1.60 to -0.86), 48 games | +2.75 (+2.26 to +3.24), 4 games | **-1.49** (-1.73 to -1.25), 96 games |

### Cost and latency

| Model | Calls per game | Output tokens per call | Fallbacks | Total, $ | Per game, $ | Per game won, $ | Mean s | Median s | 90th pct s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude-haiku-5-5` | 24.5 | 957 | 0 (0%) | 3.607 | 0.0131 | 0.0591 | 5.6 | 5.3 | 8.4 |
| `claude-opus-5-5` | 26.1 | 784 | 0 (0%) | 39.307 | 0.4679 | 1.0919 | 12.2 | 11.4 | 18.8 |
| `claude-sonnet-5-5` | 31.0 | 404 | 4 (0%) | 21.254 | 0.1610 | 0.7085 | 4.6 | 4.7 | 8.7 |
| `claude-fable-5-2` | 26.8 | 693 | 0 (0%) | 20.393 | 0.8497 | 2.9133 | 12.2 | 11.7 | 19.4 |

### Move quality

Judge: td-champion at 1 ply: every legal play of each decision with a choice is valued as the cubeless equity in points per game, and the play made is charged with the equity it gave away against the best (mp is a thousandth of a point); one decision in 100, the same ones every run

| Bot | Plays judged | Equity lost per play, mp | 95% interval, mp | Blunders (over 0.08) | Equal to the judge's | Plays that hit (judge's) | Fallbacks |
|---|---:|---:|---:|---:|---:|---:|---:|
| `td-1ply` | 46 | 0.7 | 0.0 to 1.6 | 0% | 96% | 15% (15%) | 0 (0%) |
| `td-0ply` | 6 | 11.0 | 0.0 to 28.7 | 0% | 67% | 0% (0%) | 0 (0%) |
| `pubeval` | 52 | 34.5 | 13.0 to 55.9 | 17% | 56% | 40% (37%) | 0 (0%) |
| `claude-opus-5-5` | 19 | 69.6 | 33.9 to 105.3 | 37% | 37% | 26% (26%) | 0 (0%) |
| `claude-haiku-5-5` | 74 | 77.4 | 41.6 to 113.1 | 26% | 39% | 23% (20%) | 0 (0%) |
| `claude-sonnet-5-5` | 41 | 83.6 | 52.2 to 115.1 | 39% | 29% | 34% (24%) | 0 (0%) |
| `claude-fable-5-2` | 5 | 112.0 | 0.0 to 224.8 | 40% | 20% | 0% (0%) | 0 (0%) |
| `random` | 1 | 376.6 | n/a | 100% | 0% | 100% (100%) | 0 (0%) |

### Largest mistakes

- `claude-haiku-5-5`, b1-haiku-td1/claude-haiku-5-5-vs-td-1ply#30 step 35: played `6/1* 4/2`, the judge preferred `18/13 13/11`; equity lost 862 mp. It said: "Hitting your back checker on my 1-point and tidying up the 2-point; you now have two on the bar."
- `claude-haiku-5-5`, b2-haiku-pubeval/claude-haiku-5-5-vs-pubeval#15 step 22: played `8/3 5/4`, the judge preferred `24/23 10/5`; equity lost 721 mp. It said: "Bringing a builder down to 4 and making the 3-point, a solid building play with the opponent's checkers far back."
- `claude-haiku-5-5`, b2-haiku-pubeval/claude-haiku-5-5-vs-pubeval#69 step 81: played `4/1* 3/1`, the judge preferred `6/3 3/1*`; equity lost 641 mp. It said: "Hitting your back checker and making my ace point seizes the initiative while leaving you one checker to bring around."
- `claude-sonnet-5-5`, b5-sonnet-pubeval/claude-sonnet-5-5-vs-pubeval#34 step 184: played `11/5 5/1*`, the judge preferred `22/18 19/13`; equity lost 348 mp. It said: "Hitting your second checker so both are on the bar. Good luck getting them around!"
- `claude-sonnet-5-5`, h1-haiku-sonnet/claude-haiku-5-5-vs-claude-sonnet-5-5#18 step 41: played `13/12* 13/12 6/5* 5/4*`, the judge preferred `13/12* 12/11* 6/5* 6/5`; equity lost 332 mp. It said: "Three of your checkers go to the bar, and I make my 12-point. Good luck entering!"
- `claude-fable-5-2`, f2-fable-pubeval/claude-fable-5-2-vs-pubeval#9 step 124: played `19/13 7/2`, the judge preferred `23/17 19/14`; equity lost 324 mp. It said: "Making my two-point and bringing the straggler around while my anchors wait for a shot."
- `claude-sonnet-5-5`, b5-sonnet-pubeval/claude-sonnet-5-5-vs-pubeval#8 step 17: played `20/17* 13/8`, the judge preferred `6/1 6/3`; equity lost 320 mp. It said: "Hitting on my 17-point to take away half your roll and bring a builder down."
- `claude-opus-5-5`, b7-opus-pubeval/claude-opus-5-5-vs-pubeval#18 step 48: played `13/7 13/7 7/1 7/1`, the judge preferred `24/18 13/7 13/7 7/1`; equity lost 260 mp. It said: "Bringing both midpoint checkers all the way home and keeping my back checker anchored for now."
- `claude-opus-5-5`, b6-opus-td1/claude-opus-5-5-vs-td-1ply#8 step 23: played `11/5* 4/2*`, the judge preferred `11/5* 6/4`; equity lost 181 mp. It said: "Double hit! That puts three of your checkers on the bar. Time to attack."
- `claude-opus-5-5`, b6-opus-td1/claude-opus-5-5-vs-td-1ply#18 step 20: played `13/8 13/11`, the judge preferred `13/11 6/1*`; equity lost 170 mp. It said: "Bringing two down from the midpoint to build my board. Your back checker has company coming."
- `claude-fable-5-2`, f1-fable-td1/claude-fable-5-2-vs-td-1ply#2 step 142: played `17/12 7/6`, the judge preferred `20/15 7/6`; equity lost 131 mp. It said: "Closing the six point so only the ace is open, and bringing a builder down to help finish the job."
- `claude-fable-5-2`, f1-fable-td1/claude-fable-5-2-vs-td-1ply#11 step 93: played `21/18 18/17`, the judge preferred `21/18 7/6`; equity lost 79 mp. It said: "Running one back checker home; I have a gammon to save, so every pip counts now."
