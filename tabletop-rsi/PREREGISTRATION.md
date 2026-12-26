# Forecast, written before the confirmation runs

Written 2026-12-26 (UTC). `experiments/confirm.py` refuses to start unless this file and
`results/forecast.json` are in git history. The commit time is the evidence.

## What I had already looked at

Everything on seeds 0 to 15 (80 recursive lineages of 10 generations and the transplant factorial on them),
plus smaller pilots on a previous 14-number genome and seeds 900+. The pilots suggested that the sign of the
improver effect depends on the genome step G, which is why there are five worlds. All of that is exploratory.
I also smoke-tested the H5 code on one program (8e8e8f5f) with two
discovery seeds at G = 0.03, where both improvers failed to help. Nothing on seeds 100 and above has been run.

## The question

If I only see 10 generations and the transplant table, can I say what recursion will be worth over 30
generations on new lineages?

Two laws were fitted to the transplant table.

- **constant**: gain = exp(a + phi * improver - beta * frontier) * K^lambda. This is the form used in the
  Anthropic Institute working paper. Here phi/beta lies between -0.08 and +0.05 in every world.
- **headroom**: the same, with a ceiling on capability instead of a constant rate of getting harder.

The constant law already misses what I have seen. It puts generation 10 of the discovery lineages 0.05 to 0.14 too high.
I expect the headroom law to win.

## Confirmation design

Seeds 100 to 163, 30 generations, K = 80 evaluations per generation. Arms: recursive and frozen (64 lineages
per world each), scrambled and ungated (32 per world each). Arms of a seed share their search and gate tasks.
"Advantage" is the recursive minus frozen capability of the same seed, averaged over generations 1 to 30.

## Predictions

**H1. No explosion.** In all five worlds the mean gain per generation over generations 16 to 30 is below that over 1 to 5.

**H2. The sign of the advantage follows phi.** Three worlds have a phi whose 90% interval excludes zero.
Advantage is positive at G = 0.03, negative at G = 0.007 and negative at G = 0.15.
One-sided paired t tests, Holm corrected over the three, alpha 0.05.

**H3. Size.** Predicted advantage by world:

| G | constant | headroom |
|---|---|---|
| 0.007 | -0.026 | -0.019 |
| 0.015 | +0.011 | +0.002 |
| 0.03 | +0.030 | +0.008 |
| 0.06 | -0.003 | 0.000 |
| 0.15 | -0.013 | -0.006 |

The law with the lower root mean squared error over the five worlds wins. A rival that says "zero everywhere" is scored too.
If zero wins, the assay has no forecasting value for the advantage and I will say so.

**H4. Level at generation 30.** Predictions for the recursive arm are in `results/forecast.json`. Rivals are a power-law
extension of the generation 1 to 10 learning curve and "stays where generation 10 was". Same score.

**H5. Foreign programs.** Improvers from generations 0, 5, 10 and 30 of recursive seeds 100 to 115 tune 13 programs written by
language models (`results/inventions/foreign_set.jsonl`), K = 80. These are fresh targets with headroom left, and nobody evolved
an improver on them. Outcome: gain with the generation 10 improver minus gain with the naive generation 0 improver.
Positive at G = 0.03, negative at G = 0.15. No directional claim elsewhere. Interval by two-way bootstrap over programs and seeds.

**H6. Scrambling.** At G = 0.03 the recursive arm beats the arm whose improver is a shuffled copy of the current genome.

**H7. The gate matters.** The ungated arm overstates itself more: claimed minus true capability at generation 30 is larger than in the
recursive arm, in at least four of five worlds.

## Descriptive only, no prediction

`oneshot`: the naive improver spends the whole 30-generation budget in one uninterrupted run. It is a baseline that recursion has to
beat to be worth anything in practice.

## Known limits of the estimator

On synthetic data with planted answers it put phi/beta on the right side of 1 in 192 of 192 runs. Sizes are biased toward zero
when beta is small (planted phi 1.5, beta 1.0 comes back as about 1.1 and 0.85, and the 90% interval misses). When beta is near 4, as
here, phi is recovered to within 0.03 on average, but the interval covers less often than 90% for large phi.
