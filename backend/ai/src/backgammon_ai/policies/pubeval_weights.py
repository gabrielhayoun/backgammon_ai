"""The weights of PubEval, Gerald Tesauro's benchmark evaluation, as published in 1993.

PubEval scores a position with a linear function of 122 inputs
(:mod:`backgammon_ai.policies.pubeval` explains them), with one set of weights for
races and another for positions with contact. Tesauro posted it to the
rec.games.backgammon newsgroup on 11 February 1993, as a common benchmark opponent
for backgammon programs: the C file ``pubeval.c`` and two weight files, ``WT.race``
and ``WT.cntc``.

The numbers below are those two files' numbers, verbatim and in order, five to a
line. Each line holds the five weights of one point, from the 24-point of the side
to play (the first line) down to its 1-point (the 24th line); the last line holds
the weights of the opponent's checkers on the bar and of the side's checkers borne
off.

**Source.** ``WT.race`` and ``WT.cntc`` of 10 February 1993, in Tesauro's
distribution directory at Carnegie Mellon University, which the posting names
(https://www.cs.cmu.edu/afs/cs/project/connect/code/tesauro/). They are the same,
number for number, as the copy of the posting in the rec.games.backgammon archive at
Backgammon Galore (https://www.bkgm.com/rgb/rgb.cgi?view+610).

**Licence.** None: Tesauro provided PubEval "as a public service to the backgammon
programming community", and it is in the public domain. It is credited, to Gerald
Tesauro, in the project's README.

>>> len(RACE_WEIGHTS), len(CONTACT_WEIGHTS)
(122, 122)
>>> RACE_WEIGHTS[:5]
(0.0, -0.1716, 0.2701, 0.29906, -0.08471)
"""

from typing import Final

__all__ = ["CONTACT_WEIGHTS", "INPUTS", "RACE_WEIGHTS"]

INPUTS: Final = 122
"""How many inputs PubEval has, and how many weights each set holds: five for each of
the 24 points, one for the opponent's checkers on the bar, and one for the side's
checkers borne off."""

_RACE: Final = """
   .00000   -.17160    .27010    .29906   -.08471
   .00000  -1.40375  -1.05121    .07217   -.01351
   .00000  -1.29506  -2.16183    .13246  -1.03508
   .00000  -2.29847  -2.34631    .17253    .08302
   .00000  -1.27266  -2.87401   -.07456   -.34240
   .00000  -1.34640  -2.46556   -.13022   -.01591
   .00000    .27448    .60015    .48302    .25236
   .00000    .39521    .68178    .05281    .09266
   .00000    .24855   -.06844   -.37646    .05685
   .00000    .17405    .00430    .74427    .00576
   .00000    .12392    .31202   -.91035   -.16270
   .00000    .01418   -.10839   -.02781   -.88035
   .00000   1.07274   2.00366   1.16242    .22520
   .00000    .85631   1.06349   1.49549    .18966
   .00000    .37183   -.50352   -.14818    .12039
   .00000    .13681    .13978   1.11245   -.12707
   .00000   -.22082    .20178   -.06285   -.52728
   .00000   -.13597   -.19412   -.09308  -1.26062
   .00000   3.05454   5.16874   1.50680   5.35000
   .00000   2.19605   3.85390    .88296   2.30052
   .00000    .92321   1.08744   -.11696   -.78560
   .00000   -.09795   -.83050  -1.09167  -4.94251
   .00000  -1.00316  -3.66465  -2.56906  -9.67677
   .00000  -2.77982  -7.26713  -3.40177 -12.32252
   .00000   3.42040
"""
"""``WT.race``, five weights to a line."""

_CONTACT: Final = """
   .25696   -.66937  -1.66135  -2.02487  -2.53398
  -.16092  -1.11725  -1.06654   -.92830  -1.99558
 -1.10388   -.80802    .09856   -.62086  -1.27999
  -.59220   -.73667    .89032   -.38933  -1.59847
 -1.50197   -.60966   1.56166   -.47389  -1.80390
  -.83425   -.97741  -1.41371    .24500    .10970
 -1.36476  -1.05572   1.15420    .11069   -.38319
  -.74816   -.59244    .81116   -.39511    .11424
  -.73169   -.56074   1.09792    .15977    .13786
 -1.18435   -.43363   1.06169   -.21329    .04798
  -.94373   -.22982   1.22737   -.13099   -.06295
  -.75882   -.13658   1.78389    .30416    .36797
  -.69851    .13003   1.23070    .40868   -.21081
  -.64073    .31061   1.59554    .65718    .25429
  -.80789    .08240   1.78964    .54304    .41174
 -1.06161    .07851   2.01451    .49786    .91936
  -.90750    .05941   1.83120    .58722   1.28777
  -.83711   -.33248   2.64983    .52698    .82132
  -.58897  -1.18223   3.35809    .62017    .57353
  -.07276   -.36214   4.37655    .45481    .21746
   .10504   -.61977   3.54001    .04612   -.18108
   .63211   -.87046   2.47673   -.48016  -1.27157
   .86505  -1.11342   1.24612   -.82385  -2.77082
  1.23606  -1.59529    .10438  -1.30206  -4.11520
  5.62596  -2.75800
"""
"""``WT.cntc``, five weights to a line."""

RACE_WEIGHTS: Final = tuple(float(weight) for weight in _RACE.split())
"""The weights for a race: a position in which no checker can meet another."""

CONTACT_WEIGHTS: Final = tuple(float(weight) for weight in _CONTACT.split())
"""The weights for a position in which the two sides can still meet."""
