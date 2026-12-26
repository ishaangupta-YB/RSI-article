"""Tasks, the runner, and the self-application step.

Everything an improver touches is one type: a function R^n -> R to be minimised.
Tuning a task is such a function. So is "how good is the improver with genome u".
That is what lets the improver be run on itself without any special case.
"""
import numpy as np
from numba import njit
from .opt_v0 import SOURCE as V0

L = 8                 # candidates per ask
STATE = 4096
FLOOR = 1e-8
TRAIN = (0, 1, 2, 3, 4)          # families the loop may see
SEALED = (5, 6, 7, 8, 9)         # families it never sees
NAMES = ["ellipsoid", "rosenbrock", "rastrigin", "sharp", "ackley",
         "griewank", "levy", "diffpowers", "schwefel222", "bentcigar"]


def make_tasks(M, seed, fams=TRAIN, dims=(2, 10), noise_frac=0.2):
    """M random tasks: family, dimension, rotation, shift, conditioning, noise."""
    r = np.random.default_rng(seed)
    kind = r.choice(np.array(fams), M).astype(np.int64)
    n = r.integers(dims[0], dims[1] + 1, M).astype(np.int64)
    N = int(dims[1])
    R = np.zeros((M, N, N))
    for i in range(M):
        q, _ = np.linalg.qr(r.normal(size=(n[i], n[i])))
        R[i, :n[i], :n[i]] = q
    shift = r.normal(size=(M, N)) * np.exp(r.uniform(-1, 1, (M, 1)))
    cond = r.uniform(0, 4, M)
    noise = np.where(r.random(M) < noise_frac, 0.01, 0.0)
    return kind, n, R, shift, cond, noise


@njit
def f_task(kind, n, R, shift, cond, x):
    y = np.zeros(n)
    for a in range(n):
        s = 0.0
        for b in range(n):
            s += R[a, b] * (x[b] - shift[b])
        y[a] = s
    d = max(n - 1, 1)
    v = 0.0
    if kind == 0:
        for a in range(n):
            v += 10.0 ** (cond * a / d) * y[a] ** 2
    elif kind == 1:
        for a in range(n - 1):
            p, q = y[a] + 1.0, y[a + 1] + 1.0
            v += 100.0 * (q - p * p) ** 2 + (1 - p) ** 2
    elif kind == 2:
        for a in range(n):
            v += 4 * y[a] ** 2 + 2.0 * (1 - np.cos(2 * np.pi * y[a]))
    elif kind == 3:
        for a in range(n):
            v += 10.0 ** (0.5 * cond * a / d) * abs(y[a])
    elif kind == 4:
        a1 = 0.0
        a2 = 0.0
        for a in range(n):
            a1 += y[a] ** 2
            a2 += np.cos(2 * np.pi * y[a])
        v = 20 - 20 * np.exp(-0.2 * np.sqrt(a1 / n)) + np.e - np.exp(a2 / n)
    elif kind == 5:
        p = 1.0
        for a in range(n):
            v += (5 * y[a]) ** 2 / 400.0
            p *= np.cos(5 * y[a] / np.sqrt(a + 1.0))
        v = v + 1 - p
    elif kind == 6:
        for a in range(n):
            w = 1 + y[a] / 4
            e = 1 + 10 * np.sin(np.pi * w + 1) ** 2 if a < n - 1 else 1 + np.sin(2 * np.pi * w) ** 2
            v += (w - 1) ** 2 * e
        v += np.sin(np.pi * (1 + y[0] / 4)) ** 2
    elif kind == 7:
        for a in range(n):
            v += abs(y[a]) ** (2 + 4.0 * a / d)
    elif kind == 8:
        p = 1.0
        for a in range(n):
            v += abs(y[a])
            p *= abs(y[a])
        v += p
    else:
        v = y[0] ** 2
        for a in range(1, n):
            v += 10.0 ** cond * y[a] ** 2
    return v


def build(source, boundscheck=False):
    """Compile improver source into the two loops that use it."""
    dec = njit(boundscheck=boundscheck)
    ns = {"np": np, "njit": dec}
    exec(compile(source, "<improver>", "exec"), ns)
    init, ask, tell, D = ns["init"], ns["ask"], ns["tell"], int(ns["D"])

    @dec
    def run(u, kind, n, R, shift, cond, noise, E, seed):
        """One task. Returns best-so-far log10(f/f0) after every ask."""
        np.random.seed(seed)
        S = np.zeros(STATE)
        X = np.zeros((L, n))
        F = np.zeros(L)
        x0 = np.zeros(n)
        f0 = f_task(kind, n, R, shift, cond, x0) + 1e-300
        init(S, n, L, x0, u)
        T = E // L
        curve = np.zeros(T)
        bobs = f0
        btrue = f0
        for t in range(T):
            ask(S, n, L, u, X)
            for i in range(L):
                f = f_task(kind, n, R, shift, cond, X[i])
                if not np.isfinite(f):
                    f = 1e300
                F[i] = f + noise * f0 * np.random.normal() if noise > 0 else f
                if F[i] < bobs:
                    bobs = F[i]
                    btrue = f
            tell(S, n, L, u, X, F, np.argsort(F))
            curve[t] = np.log10(min(max(btrue / f0, FLOOR), 1e3))
        return curve

    @dec
    def score(u, kind, n, R, shift, cond, noise, E, seed):
        """Mean log10(f/f0) at 1/4, 1/2 and all of the budget. Lower is better."""
        s = 0.0
        T = E // L
        for i in range(len(kind)):
            c = run(u, kind[i], n[i], R[i], shift[i], cond[i], noise[i], E, seed + i)
            s += (c[T // 4 - 1] + c[T // 2 - 1] + c[T - 1]) / 3
        return s / len(kind)

    @dec
    def curves(u, kind, n, R, shift, cond, noise, E, seed):
        out = np.zeros((len(kind), E // L))
        for i in range(len(kind)):
            out[i] = run(u, kind[i], n[i], R[i], shift[i], cond[i], noise[i], E, seed + i)
        return out

    return ns, D, run, score, curves


def build_selfapply(ns, target_score, boundscheck=False):
    """improve(u_improver, u_start, K, ...): run THIS improver on a target improver's genome.

    When target_score comes from the same source, this is literal self-application.
    """
    init, ask, tell = ns["init"], ns["ask"], ns["tell"]
    dec = njit(boundscheck=boundscheck)

    @dec
    def improve(u_imp, u_start, K, kind, n, R, shift, cond, noise, E, seed):
        d = len(u_start)
        S = np.zeros(STATE)
        X = np.zeros((L, d))
        F = np.zeros(L)
        rngs = np.zeros((K // L) + 1, np.int64)
        np.random.seed(seed)
        for t in range(len(rngs)):
            rngs[t] = np.random.randint(0, 2**31 - 1)
        init(S, d, L, u_start, u_imp)
        best = target_score(u_start, kind, n, R, shift, cond, noise, E, seed)
        ubest = u_start.copy()
        claimed = np.zeros(K // L)
        path = np.zeros((K // L, d))
        for t in range(K // L):
            np.random.seed(rngs[t])          # target_score reseeds, so reseed the improver
            ask(S, d, L, u_imp, X)
            for i in range(L):
                for j in range(d):
                    X[i, j] = min(max(X[i, j], -20.0), 20.0)
                f = target_score(X[i], kind, n, R, shift, cond, noise, E, seed)
                F[i] = f if np.isfinite(f) else 1e9
                if F[i] < best:
                    best = F[i]
                    ubest = X[i].copy()
            np.random.seed(rngs[t] ^ 12345)
            tell(S, d, L, u_imp, X, F, np.argsort(F))
            claimed[t] = best
            path[t] = ubest
        return path, claimed          # best genome so far, and its claimed score, after each round

    return improve


_cache = {}


def world(G=0.15, source=None, boundscheck=False):
    """An improver compiled with genome step G. Worlds differ ONLY in how far one genome unit moves it."""
    key = (G, source)
    if key not in _cache:
        src = source or V0
        assert "G = 0.15" in src or source, "source must define G"
        ns, D, run, score, curves = build(src.replace("G = 0.15", f"G = {G}", 1), boundscheck)
        _cache[key] = dict(ns=ns, D=D, run=run, score=score, curves=curves, G=G,
                           improve=build_selfapply(ns, score, boundscheck))
    return _cache[key]


def per_task(w, u, tasks, E, seed):
    """Anytime score of genome u on each task (capability is minus its mean)."""
    T = E // L
    return w["curves"](u, *tasks, E, seed)[:, [T // 4 - 1, T // 2 - 1, T - 1]].mean(1)


def make_tasks_len(M): return len(make_tasks(M, 0)[0])
def _suicide_for_tests(M): import os; os._exit(1)
