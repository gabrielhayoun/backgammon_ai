452 games recorded, 452 played to the end; the recorded model calls cost 46.87 dollars.

### Points per game, all opponents pooled

| Bot | Games | Won | Points per game | 95% interval |
|---|---:|---:|---:|---:|
| `td-1ply` | 452 | 379 (84%) | +1.21 | +1.10 to +1.32 |
| `claude-opus-5-5 [rag]` | 28 | 9 (32%) | -0.61 | -1.12 to -0.09 |
| `claude-opus-5-5` | 28 | 6 (21%) | -0.79 | -1.39 to -0.18 |
| `claude-haiku-5-5 [rag]` | 100 | 16 (16%) | -1.18 | -1.39 to -0.97 |
| `claude-haiku-5-5 [primer]` | 100 | 17 (17%) | -1.21 | -1.46 to -0.96 |
| `claude-sonnet-5-5 [rag]` | 48 | 8 (17%) | -1.23 | -1.56 to -0.90 |
| `claude-haiku-5-5` | 100 | 14 (14%) | -1.25 | -1.47 to -1.03 |
| `claude-sonnet-5-5` | 48 | 3 (6%) | -1.75 | -2.02 to -1.48 |

### Head to head

| Pair | Games | First won | First's points per game | 95% interval |
|---|---:|---:|---:|---:|
| `claude-haiku-5-5` v `td-1ply` | 100 | 14-86 | -1.25 | -1.47 to -1.03 |
| `claude-sonnet-5-5` v `td-1ply` | 48 | 3-45 | -1.75 | -2.02 to -1.48 |
| `claude-opus-5-5` v `td-1ply` | 28 | 6-22 | -0.79 | -1.39 to -0.18 |
| `claude-haiku-5-5 [rag]` v `td-1ply` | 100 | 16-84 | -1.18 | -1.39 to -0.97 |
| `claude-haiku-5-5 [primer]` v `td-1ply` | 100 | 17-83 | -1.21 | -1.46 to -0.96 |
| `claude-sonnet-5-5 [rag]` v `td-1ply` | 48 | 8-40 | -1.23 | -1.56 to -0.90 |
| `claude-opus-5-5 [rag]` v `td-1ply` | 28 | 9-19 | -0.61 | -1.12 to -0.09 |

### Against the benchmarks

| Model | v `td-1ply` |
|---|---:|
| `claude-haiku-5-5` | -1.25 (-1.47 to -1.03), 100 games |
| `claude-sonnet-5-5` | -1.75 (-2.02 to -1.48), 48 games |
| `claude-opus-5-5` | -0.79 (-1.39 to -0.18), 28 games |
| `claude-haiku-5-5 [rag]` | -1.18 (-1.39 to -0.97), 100 games |
| `claude-haiku-5-5 [primer]` | -1.21 (-1.46 to -0.96), 100 games |
| `claude-sonnet-5-5 [rag]` | -1.23 (-1.56 to -0.90), 48 games |
| `claude-opus-5-5 [rag]` | -0.61 (-1.12 to -0.09), 28 games |

### Cost and latency

| Model | Calls per game | Output tokens per call | Fallbacks | Total, $ | Per game, $ | Per game won, $ | Mean s | Median s | 90th pct s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude-haiku-5-5` | 22.2 | 975 | 0 (0%) | 1.213 | 0.0121 | 0.0867 | 5.7 | 5.4 | 8.6 |
| `claude-sonnet-5-5` | 28.5 | 418 | 1 (0%) | 7.450 | 0.1552 | 2.4834 | 4.8 | 4.9 | 8.9 |
| `claude-opus-5-5` | 26.1 | 789 | 0 (0%) | 13.282 | 0.4744 | 2.2137 | 12.9 | 11.7 | 19.2 |
| `claude-haiku-5-5 [rag]` | 21.7 | 960 | 0 (0%) | 1.280 | 0.0128 | 0.0800 | 5.4 | 5.3 | 8.3 |
| `claude-haiku-5-5 [primer]` | 21.8 | 1,053 | 0 (0%) | 1.468 | 0.0147 | 0.0864 | 5.9 | 5.7 | 9.4 |
| `claude-sonnet-5-5 [rag]` | 26.3 | 444 | 2 (0%) | 8.193 | 0.1707 | 1.0241 | 4.6 | 4.8 | 8.2 |
| `claude-opus-5-5 [rag]` | 25.4 | 775 | 0 (0%) | 13.987 | 0.4995 | 1.5541 | 11.9 | 11.7 | 18.5 |

### Move quality

Judge: td-champion at 1 ply: every legal play of each decision with a choice is valued as the cubeless equity in points per game, and the play made is charged with the equity it gave away against the best (mp is a thousandth of a point)

| Bot | Plays judged | Equity lost per play, mp | 95% interval, mp | Blunders (over 0.08) | Equal to the judge's | Plays that hit (judge's) | Fallbacks |
|---|---:|---:|---:|---:|---:|---:|---:|
| `td-1ply` | 10937 | 0.2 | 0.2 to 0.3 | 0% | 99% | 24% (24%) | 0 (0%) |
| `claude-opus-5-5 [rag]` | 712 | 53.8 | 42.6 to 65.0 | 22% | 49% | 22% (16%) | 0 (0%) |
| `claude-opus-5-5` | 731 | 65.2 | 49.4 to 81.0 | 27% | 46% | 26% (15%) | 0 (0%) |
| `claude-haiku-5-5 [rag]` | 2173 | 65.7 | 59.2 to 72.1 | 25% | 44% | 20% (17%) | 0 (0%) |
| `claude-haiku-5-5 [primer]` | 2178 | 69.4 | 62.9 to 75.9 | 27% | 43% | 17% (16%) | 0 (0%) |
| `claude-haiku-5-5` | 2225 | 71.7 | 64.6 to 78.7 | 28% | 41% | 22% (18%) | 0 (0%) |
| `claude-sonnet-5-5 [rag]` | 1262 | 74.1 | 64.3 to 83.8 | 29% | 42% | 27% (19%) | 2 (0%) |
| `claude-sonnet-5-5` | 1367 | 83.1 | 72.7 to 93.5 | 32% | 35% | 32% (21%) | 1 (0%) |

### Against the same model without strategy notes

| Bot | Opponent | Units | Points per game, without to with | Paired difference (95% interval) | Equity lost per play, mp, without to with | Difference, mp (95% interval) | Blunders, without to with | Plays that hit, without to with (judge's) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude-haiku-5-5 [rag]` | `td-1ply` | 50 | -1.25 to -1.18 | +0.07 (-0.23 to +0.37) | 71.7 to 65.7 | -6.0 (-15.6 to 3.6) | 28% to 25% | 22% to 20% (17%) |
| `claude-haiku-5-5 [primer]` | `td-1ply` | 50 | -1.25 to -1.21 | +0.04 (-0.26 to +0.34) | 71.7 to 69.4 | -2.2 (-11.8 to 7.3) | 28% to 27% | 22% to 17% (16%) |
| `claude-sonnet-5-5 [rag]` | `td-1ply` | 24 | -1.75 to -1.23 | +0.52 (+0.14 to +0.91) | 83.1 to 74.1 | -9.0 (-23.3 to 5.2) | 32% to 29% | 32% to 27% (19%) |
| `claude-opus-5-5 [rag]` | `td-1ply` | 14 | -0.79 to -0.61 | +0.18 (-0.53 to +0.89) | 65.2 to 53.8 | -11.4 (-30.7 to 8.0) | 27% to 22% | 26% to 22% (16%) |

### Largest mistakes

- `claude-haiku-5-5 [rag]`, r1-haiku-rag/claude-haiku-5-5-vs-td-1ply#35 step 31: played `13/8 8/3 6/1 6/1`, the judge preferred `23/18 18/13 13/8 8/3`; equity lost 1389 mp. It said: "I make my 3-point and build a strong five-point board while you have two checkers on the bar."
- `claude-sonnet-5-5 [rag]`, r3-sonnet-rag/claude-sonnet-5-5-vs-td-1ply#20 step 21: played `6/2* 4/2`, the judge preferred `11/7 9/7`; equity lost 1326 mp. It said: "Pointing on your blot on my 2-point with a hit and a fresh point made."
- `claude-haiku-5-5 [primer]`, r2-haiku-primer/claude-haiku-5-5-vs-td-1ply#12 step 51: played `16/14 16/14 6/4 6/4`, the judge preferred `5/3* 5/3 3/1* 3/1`; equity lost 1257 mp. It said: "I make my 4-point with no risk and bring my 16s down to build my structure."
- `claude-haiku-5-5`, b1-haiku-td1/claude-haiku-5-5-vs-td-1ply#71 step 55: played `6/1 4/2*`, the judge preferred `5/off 3/1`; equity lost 1232 mp. It said: "Hitting loose on the 2-point to gain tempo and slow your back checker's escape."
- `claude-opus-5-5`, b6-opus-td1/claude-opus-5-5-vs-td-1ply#9 step 164: played `20/14 6/1*`, the judge preferred `23/17 23/18`; equity lost 1141 mp. It said: "Taking the hit on your last checker and bringing a builder home. Let's see if I can trap it!"
- `claude-sonnet-5-5`, b4-sonnet-td1/claude-sonnet-5-5-vs-td-1ply#45 step 29: played `8/2* 5/3*`, the judge preferred `24/22 22/16`; equity lost 1102 mp. It said: "Two checkers hit at once, picking up both of your blots and keeping the pressure on."
- `claude-haiku-5-5 [rag]`, r1-haiku-rag/claude-haiku-5-5-vs-td-1ply#34 step 21: played `5/1* 4/2*`, the judge preferred `14/10 10/8`; equity lost 1034 mp. It said: "A double hit: two of your checkers go on the bar, and I'm happy to trade blots while my home board is still coming together."
- `claude-haiku-5-5`, b1-haiku-td1/claude-haiku-5-5-vs-td-1ply#67 step 36: played `6/3* 5/4*`, the judge preferred `21/18 18/17*`; equity lost 1022 mp. It said: "Double hit on your 3 and 4 points puts two of your checkers on the bar and gains a lot of tempo."
- `claude-haiku-5-5`, b1-haiku-td1/claude-haiku-5-5-vs-td-1ply#29 step 111: played `12/6 10/6`, the judge preferred `23/17 17/13`; equity lost 1000 mp. It said: "Nicely played on your side; I'm bringing checkers home and making the 6-point, though the race is clearly yours."
- `claude-haiku-5-5 [rag]`, r1-haiku-rag/claude-haiku-5-5-vs-td-1ply#8 step 170: played `19/15 15/11 14/10 10/6`, the judge preferred `20/16 19/15 16/12 15/11`; equity lost 1000 mp. It said: "You have a clear race lead, so I'll just bring my checkers home as efficiently as I can, well played on your side."
- `claude-haiku-5-5 [primer]`, r2-haiku-primer/claude-haiku-5-5-vs-td-1ply#23 step 80: played `7/2 4/2`, the judge preferred `7/2 2/off`; equity lost 1000 mp. It said: "Making my 2-point with 7/2 4/2 keeps everything tidy while you bring your last checker around."
- `claude-haiku-5-5 [primer]`, r2-haiku-primer/claude-haiku-5-5-vs-td-1ply#30 step 100: played `bar/21 13/8`, the judge preferred `bar/20 20/16`; equity lost 1000 mp. It said: "The race is clearly over, so I'll just bring my checkers around and enjoy the game. Well played."
- `claude-sonnet-5-5`, b4-sonnet-td1/claude-sonnet-5-5-vs-td-1ply#42 step 156: played `6/5 3/off`, the judge preferred `5/2 2/1`; equity lost 869 mp. It said: "Bearing off a checker while keeping the board tidy; good luck getting that checker back around."
- `claude-sonnet-5-5`, b4-sonnet-td1/claude-sonnet-5-5-vs-td-1ply#7 step 161: played `4/2* 4/3`, the judge preferred `7/5 7/6`; equity lost 847 mp. It said: "Hitting your straggler on the 2-point and tidying up; I need every chance I can get in this race."
- `claude-opus-5-5`, b6-opus-td1/claude-opus-5-5-vs-td-1ply#15 step 197: played `12/11 5/3`, the judge preferred `22/20 6/5`; equity lost 768 mp. It said: "Making my 5-point to tighten the board, and bringing a builder down to cover the 6."
- `claude-sonnet-5-5 [rag]`, r3-sonnet-rag/claude-sonnet-5-5-vs-td-1ply#40 step 120: played `13/9 13/9 9/5 9/5`, the judge preferred `24/20 20/16 13/9 13/9`; equity lost 755 mp. It said: "I'm keeping my back checker home in case you leave a shot, and tidying up by making my 5-point."
- `claude-sonnet-5-5 [rag]`, r3-sonnet-rag/claude-sonnet-5-5-vs-td-1ply#37 step 35: played `8/2* 5/2`, the judge preferred `24/21 21/15*`; equity lost 748 mp. It said: "Hitting a second checker and making my 2-point to keep you on the bar. Good luck entering!"
- `claude-opus-5-5`, b6-opus-td1/claude-opus-5-5-vs-td-1ply#5 step 17: played `4/1* 4/2*`, the judge preferred `24/22 8/5`; equity lost 746 mp. It said: "Two on the bar! I'm hitting both of your blots and going on the attack."
- `claude-opus-5-5 [rag]`, r4-opus-rag/claude-opus-5-5-vs-td-1ply#27 step 13: played `6/3* 6/4*`, the judge preferred `6/4* 4/1`; equity lost 695 mp. It said: "Two on the bar! Going after both of your blots while your board is still weak."
- `claude-opus-5-5 [rag]`, r4-opus-rag/claude-opus-5-5-vs-td-1ply#8 step 121: played `13/10 3/1*`, the judge preferred `21/18 20/18`; equity lost 651 mp. It said: "Way behind in the race, so I'm hitting your back checker and bringing a builder down."
- `claude-opus-5-5 [rag]`, r4-opus-rag/claude-opus-5-5-vs-td-1ply#10 step 94: played `23/22 11/6`, the judge preferred `22/17 22/21`; equity lost 634 mp. It said: "Slotting my 6-point to try to close you out, and tucking a back checker onto 22."
