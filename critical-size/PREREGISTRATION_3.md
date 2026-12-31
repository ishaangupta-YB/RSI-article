# Does recursion pay after all? A fresh test

Written 31 December 2026 at 04:59 UTC, after I had seen the sealed exam for most of the main run and before any line below had started.

**Why.** I had predicted that agents which rewrite their own `improve()` do no better than agents whose rewriting is always done by mine. In the main run the four brains above the
critical size with complete data (DeepSeek V4.1 Flash, Gemma 4 26B, MiMo V2.6 Flash, Qwen3.8 27B) were all better with recursion on the sealed exam, by 6 to 11 points. On the judge's kinds of tasks the gap was
small. With 3 lines per cell this can be luck, and I noticed it after the fact. So it needs new data.

**Design.** The five brains of the main list that improved their agents: the four above and GLM 5.3 Flash. Two ways of living, `judged` and `frozen`. 6 new replicates each, with new task seeds (`--seed 500`), 8 brain calls
per line, so 60 new lines. No line from the main run is used. If the provider becomes unavailable, I analyse the replicates that are complete for a brain in both ways of living, and say so.

**Measure.** Share solved on a new sealed exam, 220 tasks from the same two sealed kinds, 20 per family, seed 43000. Same exam for every final version, run once.

**Test.** Mean of judged minus frozen, averaged over brains with equal weight. 95% interval from a bootstrap that resamples lines within each brain and way of living. Two-sided permutation test that shuffles
the two labels within each brain.

**Prediction.** I expect the gap to shrink but stay above zero, and I give it an even chance that the interval excludes zero. If it includes zero, I will say that recursion was not shown to pay.

## Amendment, 31 December 2026, 08:25 UTC, before the sealed exam was run

The clock killed `improve()` in 2 of the 412 births so far while it was still waiting for the provider (see the third amendment of `PREREGISTRATION.md`). Both were in frozen lines, MiMo replicate 1 and Gemma replicate 5,
so leaving them in would have favoured recursion. They and the 3 births after them are taken back, and the two lines go on from there. Design, measure and test are unchanged. I have seen the judge's scores of single
births while watching the run, but no comparison of the two groups and no sealed score.

## Outcome, 31 December 2026, 11:00 UTC

All 60 lines complete. Judged minus frozen -0.2 points, 95% interval -4.0 to +3.6, p = 0.95. The interval includes zero, so recursion was not shown to pay. My prediction that the gap stays above zero was wrong.
