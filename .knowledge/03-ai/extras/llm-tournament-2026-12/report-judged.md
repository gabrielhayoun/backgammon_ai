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

Judge: td-champion at 1 ply: every legal play of each decision with a choice is valued as the cubeless equity in points per game, and the play made is charged with the equity it gave away against the best (mp is a thousandth of a point)

| Bot | Plays judged | Equity lost per play, mp | 95% interval, mp | Blunders (over 0.08) | Equal to the judge's | Plays that hit (judge's) | Fallbacks |
|---|---:|---:|---:|---:|---:|---:|---:|
| `td-1ply` | 4639 | 0.3 | 0.2 to 0.4 | 0% | 99% | 25% (26%) | 0 (0%) |
| `td-0ply` | 988 | 7.6 | 5.8 to 9.5 | 2% | 76% | 23% (24%) | 0 (0%) |
| `pubeval` | 5189 | 27.0 | 25.0 to 29.1 | 11% | 61% | 26% (26%) | 0 (0%) |
| `claude-fable-5-2` | 642 | 47.4 | 32.3 to 62.5 | 19% | 49% | 22% (19%) | 0 (0%) |
| `claude-opus-5-5` | 2192 | 60.7 | 51.4 to 70.1 | 23% | 48% | 28% (20%) | 0 (0%) |
| `claude-haiku-5-5` | 6760 | 69.2 | 65.1 to 73.2 | 27% | 43% | 24% (21%) | 0 (0%) |
| `claude-sonnet-5-5` | 4089 | 82.6 | 75.4 to 89.9 | 31% | 39% | 33% (24%) | 4 (0%) |
| `random` | 308 | 164.4 | 144.3 to 184.5 | 61% | 9% | 10% (26%) | 0 (0%) |

### Largest mistakes

- `claude-haiku-5-5`, b1-haiku-td1/claude-haiku-5-5-vs-td-1ply#71 step 55: played `6/1 4/2*`, the judge preferred `5/off 3/1`; equity lost 1232 mp. It said: "Hitting loose on the 2-point to gain tempo and slow your back checker's escape."
- `claude-opus-5-5`, h2-haiku-opus/claude-haiku-5-5-vs-claude-opus-5-5#2 step 40: played `8/2* 5/4*`, the judge preferred `24/23 23/17*`; equity lost 1207 mp. It said: "Double hit! Two of yours go to the bar while I try to close you out."
- `claude-opus-5-5`, b6-opus-td1/claude-opus-5-5-vs-td-1ply#9 step 164: played `20/14 6/1*`, the judge preferred `23/17 23/18`; equity lost 1141 mp. It said: "Taking the hit on your last checker and bringing a builder home. Let's see if I can trap it!"
- `claude-sonnet-5-5`, b5-sonnet-pubeval/claude-sonnet-5-5-vs-pubeval#24 step 116: played `24/20* 6/1*`, the judge preferred `24/19 24/20*`; equity lost 1139 mp. It said: "Hitting on both ends to keep you on the bar while I try to gain some ground."
- `claude-sonnet-5-5`, h3-sonnet-opus/claude-sonnet-5-5-vs-claude-opus-5-5#4 step 109: played `5/off 1/off`, the judge preferred `6/1 4/3`; equity lost 1111 mp. It said: "Bearing off two checkers and keeping things tidy; good luck with the entry."
- `claude-sonnet-5-5`, b4-sonnet-td1/claude-sonnet-5-5-vs-td-1ply#45 step 29: played `8/2* 5/3*`, the judge preferred `24/22 22/16`; equity lost 1102 mp. It said: "Two checkers hit at once, picking up both of your blots and keeping the pressure on."
- `claude-haiku-5-5`, b3-haiku-td0/claude-haiku-5-5-vs-td-0ply#8 step 112: played `10/6* 5/4`, the judge preferred `10/6* 2/1`; equity lost 1091 mp. It said: "Hitting on my 6-point while keeping points 1 through 5, so you can only return in with 6s."
- `claude-opus-5-5`, b7-opus-pubeval/claude-opus-5-5-vs-pubeval#14 step 17: played `7/2* 4/1*`, the judge preferred `13/8 8/5`; equity lost 1050 mp. It said: "Two checkers on the bar! I'm going for the blitz to make up the race deficit."
- `claude-haiku-5-5`, b1-haiku-td1/claude-haiku-5-5-vs-td-1ply#67 step 36: played `6/3* 5/4*`, the judge preferred `21/18 18/17*`; equity lost 1022 mp. It said: "Double hit on your 3 and 4 points puts two of your checkers on the bar and gains a lot of tempo."
- `claude-fable-5-2`, f2-fable-pubeval/claude-fable-5-2-vs-pubeval#9 step 116: played `9/4 8/7`, the judge preferred `23/18 9/8`; equity lost 847 mp. It said: "Slotting my four point and bringing a builder closer, hoping to shut your last checker in."
- `claude-fable-5-2`, f1-fable-td1/claude-fable-5-2-vs-td-1ply#3 step 120: played `7/1* 6/1`, the judge preferred `21/16 7/1*`; equity lost 612 mp. It said: "Hitting your straggler and making my ace point; let's see if you can get back in."
- `claude-fable-5-2`, f1-fable-td1/claude-fable-5-2-vs-td-1ply#6 step 65: played `6/1 5/1`, the judge preferred `13/8 8/4`; equity lost 495 mp. It said: "Making my one-point to close the board; your checker on the bar will have to wait a while."
