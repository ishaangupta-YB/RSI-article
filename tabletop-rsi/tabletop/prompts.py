"""Prompts for the inventor agents."""
SPEC = """You are improving a black-box optimizer. The optimizer is also used to tune ITS OWN constants, so a
better optimizer makes the next round of improvement better.

INTERFACE (numba nopython mode; `np` and `njit` are already in scope; write NO imports):
  D = <int>                      number of tunable constants, 4 <= D <= 56
  @njit def init(S, n, L, x0, u)            set up the flat float64 state vector S (length 4096) at start point x0
  @njit def ask(S, n, L, u, X)              fill X[L, n] with L candidate points
  @njit def tell(S, n, L, u, X, F, order)   learn from values F[L] (LOWER is better); order = argsort(F)
Rules
  - L is always 8. n ranges from 2 to 56, so S has room for an n x n matrix plus a few vectors (3136 + 960).
  - Rank-based or scale-invariant logic only: objectives differ by many orders of magnitude.
  - u is a float64 vector of length D. u = 0 must be your best guess at good defaults. Every constant that
    matters should be value = default * exp(G * u[i]) or default + G * u[i], with G = 0.15 at top level.
  - Helper @njit functions are allowed. Allowed: loops, np math, np.random.normal/random/randint, local arrays.
  - Forbidden: imports, np.linalg, try, classes, lambdas, names starting with underscore, np.random.seed.
  - The optimizer never learns the budget. It must be good early AND late.
  - Numba pitfalls: define D and G as literals at top level of your code block; array shapes must be ints
    (use n, L or int(...)); no keyword arguments to np.random; no fancy indexing; no lists; no np.dot on views;
    a variable must keep one type. Index S explicitly with loops.
TEST: start 0, optimum at a random point roughly distance 1 to 5 away per problem. Budget 400 evaluations (50 rounds).
  Dimension 2 to 10. Families: rotated ill-conditioned ellipsoid, rotated Rosenbrock, Rastrigin-like, sharp
  ridge (sum of abs), Ackley. 20 percent have 1 percent observation noise.
SCORE: mean of log10(f_best / f_start) at 100, 200 and 400 evaluations. Lower is better.
"""

INVENT = SPEC + """
CURRENT OPTIMIZER (score {score:.2f} with u = 0, {tuned:.2f} after its constants were tuned; a textbook CMA-ES scores -2.19):
```python
{source}
```
{extra}
Write a NEW optimizer that beats both numbers. Direction to explore: {direction}
Think briefly, then answer with ONE python code block with the complete source and nothing else.
"""

DIRECTIONS = [
    "learn the full covariance from few samples (rank-one plus rank-mu updates kept as an n x n matrix with a hand-written Cholesky or direct C^(1/2) update), with step-size control tuned for a population of 8",
    "a hybrid: half the candidates from a covariance-adapted Gaussian, the rest from differences between stored elites and from the best point",
    "small-population evolution strategy with active (negative) covariance updates and faster learning rates than textbook CMA-ES",
    "keep an archive of the last ~30 points inside S and fit a cheap local quadratic or linear model to propose some candidates",
    "restarts and step-size re-expansion when stagnating, combined with a fast covariance or direction learner",
    "your own idea, the least conventional one you believe can win at 100 to 400 evaluations",
]

REPAIR = """Your optimizer failed to run:

ERROR: {error}

Here is your code:
```python
{source}
```
Fix it with the smallest change that keeps your algorithm. Answer with ONE python code block with the complete source.
Remember: `D = <int>` and `G = 0.15` must be literals at the top level, no imports, numba nopython mode,
S has length 4096, n can be as large as 56.
"""
