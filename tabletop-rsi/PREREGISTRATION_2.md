# Second forecast, for the code-rewriting loop

Written 2026-12-26, after rounds 1 to 4 of `evolve.py` and before `experiments/cross.py` has run.

**What I had seen.** In the loop, every rewrite was tuned once by the reigning champion and once by the original. Over 25 rewrites
the champion's version ended 0.076 higher on average (uncorrected p = 0.04), with one seed each. That is why this test exists.

**Question.** Does the improved improver improve programs better than the original does?

**Design.** Three tuners: the original at its defaults, the original after tuning itself, and the final champion when today's
rewriting loop stops. Targets: every rewrite that passed validation, minus the champion's own source. Eight seeds, same task draws for all tuners, one tuning run
of 80 and 240 evaluations from each program's own defaults, no gate, true capability on 1,000 tasks.

**Predictions.** Primary: champion minus original at 80 evaluations is above zero, 95% interval from a two-way bootstrap over programs and seeds.
Secondary, no direction claimed: self-tuned minus original, champion minus self-tuned, and everything at 240 evaluations.

**Caveat known in advance.** Many targets are relatives of the champion, because they were written from it or from its ancestors.
Results are also reported separately for round 1 programs, which were written from the original.
