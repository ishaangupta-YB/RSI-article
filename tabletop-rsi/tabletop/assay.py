"""Fit the idea production function to transplant data and forecast loops from it.

Jones et al. (Anthropic Institute WP 2026-04), eq. (2) with (4):  dQ/Q = q (Q_improver K)^lam Q_frontier^-beta.
They note AECI is linear in ln Q (eq. 9). Capability p plays that role here, so
    E[gain | improver g, frontier s, K] = exp(a + phi p_g - bet p_s) (K/80)^lam
phi: what a better IMPROVER adds. bet: how much harder gains get as the FRONTIER moves.
On the diagonal p_g = p_s only (phi - bet) is visible. The factorial separates them.
If the law holds, progress p' = exp(a + (phi-bet) p) explodes when phi/bet > 1. The ratio does not
depend on the units of p. [ASSUMPTION] gain is fitted in levels, so failed runs (gain 0) stay in.
"""
import numpy as np
from scipy.optimize import least_squares

C = 1.9   # centring constant for p, keeps the fit well conditioned


def rows(trans, gated=True):
    r = []
    for li, t in enumerate(trans):
        for c in t["cells"]:
            r.append((li, c["pg"], c["ps"], c["K"], c["gain"] * (c["ok"] if gated else 1), c["g"], c["s"]))
    return np.array(r, float)


def fit(R, start=None):
    pg, ps, lk, y = R[:, 1] - C, R[:, 2] - C, np.log(R[:, 3] / 80), R[:, 4]
    def res(t):
        return np.exp(np.clip(t[0] + t[1] * pg - t[2] * ps + t[3] * lk, -20, 5)) - y
    best = None
    for s in ([start] if start is not None else [[-2.5, 0, 1, .5], [-2.5, 1, 2, .5], [-2.5, -1, 1, .3]]):
        o = least_squares(res, s)
        if best is None or o.cost < best.cost:
            best = o
    return best.x


def bootstrap(R, B=300, seed=0):
    """Resample whole lineages, because cells of one lineage are not independent."""
    r = np.random.default_rng(seed)
    ids = np.unique(R[:, 0])
    groups = {i: R[R[:, 0] == i] for i in ids}
    t0 = fit(R)
    return t0, np.array([fit(np.vstack([groups[i] for i in r.choice(ids, len(ids))]), t0) for _ in range(B)])


def gain(t, pg, ps, K=80):
    return np.exp(np.clip(t[0] + t[1] * (pg - C) - t[2] * (ps - C) + t[3] * np.log(K / 80), -20, 1))


def simulate(t, p0, gens, arm="recursive"):
    p = [p0]
    for _ in range(gens):
        p.append(p[-1] + gain(t, p[-1] if arm == "recursive" else p0, p[-1]))
    return np.array(p)


def synthetic(R, truth, noise, rng):
    """Same design as the real data, with gains drawn from a law we chose."""
    S = R.copy()
    mu = np.exp(truth[0] + truth[1] * (R[:, 1] - C) - truth[2] * (R[:, 2] - C) + truth[3] * np.log(R[:, 3] / 80))
    y = mu + rng.normal(0, noise, len(R))
    S[:, 4] = np.where(y > 0.02, y, 0.0)          # crude gate, as in the real loop
    S[:, 1] += rng.normal(0, 0.01, len(R))        # measurement error in p
    S[:, 2] += rng.normal(0, 0.01, len(R))
    return S
