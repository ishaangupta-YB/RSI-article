# Reproduction notes: Jones et al., "Recursive self-improvement and the pace of AI progress"

Anthropic Institute Working Paper 2026-04. [PDF](https://www.anthropic.com/research/working-papers/2026-04/recursive-self-improvement-and-the-pace-of-ai-progress.pdf)

**What is replicated.** The forward model. Given the printed a and b0, do the printed long-run slopes and
singularity dates in Tables D1 and D2 follow from the printed equations? Run `python3 replication/jones2026.py`.

**What is not.** The estimates of b0. The 18 AECI points are only plotted, not tabulated.

| Choice | Value | Status |
|---|---|---|
| Law of motion | eq. (7), (10), footnote 8 | Specified |
| Rising elasticity | eq. (25), long run eq. (26) | Specified |
| Compute 5x, researchers 2x per year | ln 5, ln 2 | Specified, Sec. 3.2 |
| sigma, s_K0, date of s_K0 | 1.1, 0.75, 21 April 2026 | Specified, Sec. 4 and App. B |
| Slope of the index on 21 April 2026 | 32.3 points per year | [ASSUMPTION] The paper starts from the fitted path, whose slope is not printed. I use the recent pace. |
| Integrator and step | Euler with a step that shrinks near the blow-up | [UNSPECIFIED] |

**Result.** 24 of 24 cells agree within one month, or one percent for slopes, once b0 is allowed to move inside its printed rounding.
Most of my dates come out up to a month early, which is what a slightly too high starting slope would do.
The one cell that settles instead of exploding (lambda 1, c = 8, 3,435 points per year) is so sensitive that the
rounding of b0 alone spans 1,300 to 6,400. That is a property of the model worth knowing: near the threshold, the third decimal decides.
