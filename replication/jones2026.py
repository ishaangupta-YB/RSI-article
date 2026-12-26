"""Replication of the forward model in Jones et al. (Anthropic Institute WP 2026-04), from its printed parameters.

We cannot refit: the 18 AECI points are only in a figure. We take the printed (a, b0) and check that the published
long-run slopes and singularity dates follow from the published equations.
"""
import math
from datetime import date, timedelta

GK, GL = math.log(5), math.log(2)   # Sec 3.2: compute grows 5x per year, researchers 2x
SIGMA = 1.1                         # Sec 4
T0 = date(2026, 4, 21)              # App. B: date on which s_K0 is set
SLOPE0 = 32.3                       # [ASSUMPTION] slope at T0 = recent pace, 32 points/yr (Table D1 footer, 32.3 in Sec 1)


def g_kappa(s): return s * GK + (1 - s) * GL                       # eq. (6)


def constant(lam, b, s=0.75):
    """eqs (7), (8), (10) and footnote 8. Returns ('slope', points/yr) or ('date', day AECI is infinite)."""
    a = lam * g_kappa(s)
    if b < 0: return "slope", -a / b
    return "date", T0 + timedelta(days=365.25 / a * math.log(1 + a / (b * SLOPE0)))


def rising(lam, b0, c, s0=0.75, dt=1e-4, horizon=40):
    """eq. (25), integrated in log time steps. Long run from eq. (26)."""
    beta = s0 * lam - c * b0                                       # below eq. (25)
    if beta > lam: return "slope", c * lam * GK / (beta - lam)     # eq. (26)
    rho, z, x, t = 1 - 1 / SIGMA, math.log(s0 / (1 - s0)), math.log(SLOPE0), 0.0
    while t < horizon:
        s, v = 1 / (1 + math.exp(-z)), math.exp(x)
        if v > 1e9: return "date", T0 + timedelta(days=365.25 * t)
        h = min(dt * 50, 0.002 * c / v)                            # [ASSUMPTION] step size, small near the blow-up
        x += h * (lam * g_kappa(s) + (lam * s - beta) / c * v)
        z += h * rho * (v / c + GK - GL)
        t += h
    return "slope", float("nan")


D1 = {(.75, .1): (.014, "2028-05"), (.75, .25): (.005, "2029-07"), (.75, .5): (-.009, 80), (.75, 1): (-.036, 38),
      (.5, .1): (.015, "2028-04"), (.5, .25): (.008, "2029-01"), (.5, .5): (-.004, 145), (.5, 1): (-.027, 42),
      (.9, .1): (.013, "2028-05"), (.9, .25): (.004, "2030-01"), (.9, .5): (-.011, 66), (.9, 1): (-.042, 36)}
D2 = {(.1, 4): (.016, "2027-11"), (.25, 4): (.009, "2027-10"), (.5, 4): (-.001, "2027-08"), (1, 4): (-.023, "2027-07"),
      (.1, 6): (.015, "2028-01"), (.25, 6): (.007, "2028-02"), (.5, 6): (-.005, "2028-04"), (1, 6): (-.029, "2028-07"),
      (.1, 8): (.015, "2028-02"), (.25, 8): (.007, "2028-06"), (.5, 8): (-.006, "2028-12"), (1, 8): (-.032, 3435)}


def show(r): return f"{r[1]:.0f} pts/yr" if r[0] == "slope" else r[1].strftime("%Y-%m")


def compare():
    """The tables print b to three decimals, so each cell is an interval: evaluate at b - 0.0005, b, b + 0.0005."""
    out = []
    for name, table, f in (("D1", D1, lambda k, b: constant(k[1], b, k[0])), ("D2", D2, lambda k, b: rising(k[0], b, k[1]))):
        for k, (b, want) in table.items():
            r = [f(k, b + d) for d in (-.0005, 0, .0005)]
            if isinstance(want, str):
                mon = [x[1].year * 12 + x[1].month for x in r if x[0] == "date"]
                w = int(want[:4]) * 12 + int(want[5:])
                ok = bool(mon) and min(mon) - 1 <= w <= max(mon) + 1
            else:
                v = [x[1] for x in r if x[0] == "slope"]
                ok = bool(v) and min(v) * .99 <= want and (want <= max(v) * 1.01 or len(v) < 3)
            out.append((name, k, want, [show(x) for x in r], ok))
    return out


if __name__ == "__main__":
    rows = compare()
    for r in rows: print(*r, sep="  ")
    print(sum(r[-1] for r in rows), "of", len(rows), "published cells recovered to within one month or one percent, given the rounding of b")
