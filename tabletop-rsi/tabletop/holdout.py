"""The final exam. Same score for every method: mean log10(f/f0) at 100, 200 and 400 evaluations, on tasks nobody trained on."""
import numpy as np
from .core import build, make_tasks, f_task, TRAIN, SEALED, FLOOR
E = 400
SPLITS = dict(train=dict(fams=TRAIN, dims=(2, 10)), sealed=dict(fams=SEALED, dims=(2, 10)), sealed_big=dict(fams=SEALED, dims=(11, 30)))


def tasks(split, chunk, M=20): return make_tasks(M, 20_000_000 + 1000 * list(SPLITS).index(split) + chunk, **SPLITS[split])


def external(method, T, i, seed, opts=None):
    """A standard optimizer on task i, scored exactly like ours: it sees noisy values, we record the true value of its best pick."""
    k, n, R, s, c, z = (x[i] for x in T); r = np.random.default_rng(seed); opts = opts or {}
    f0 = f_task(k, n, R, s, c, np.zeros(n)); st = [f0, f0]; curve = []
    def g(x):
        t = f_task(k, n, R, s, c, np.asarray(x, float)); o = t + z * f0 * r.normal() if z > 0 else t
        if o < st[0]: st[0], st[1] = o, t
        curve.append(np.log10(min(max(st[1] / f0, FLOOR), 1e3))); return o
    if method == "cma-es":
        import cma
        while len(curve) < E:
            o = dict(seed=int(r.integers(1, 2**31)), verbose=-9, maxfevals=E - len(curve))
            if opts.get("pop"): o["popsize"] = opts["pop"]
            es = cma.CMAEvolutionStrategy(np.zeros(n), opts.get("sigma", 0.5), o)
            while not es.stop() and len(curve) < E: X = es.ask(); es.tell(X, [g(x) for x in X])
    elif method == "random":
        for _ in range(E): g(r.normal(size=n) * 1.5)
    elif method == "tpe":
        import optuna; optuna.logging.set_verbosity(optuna.logging.ERROR)
        st_ = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=seed, multivariate=True)); st_.enqueue_trial({str(j): 0.0 for j in range(n)}); st_.optimize(lambda t: g([t.suggest_float(str(j), -4, 4) for j in range(n)]), n_trials=E)
    elif method == "nelder-mead":
        from scipy.optimize import minimize as m
        x = np.zeros(n)
        while len(curve) < E: m(g, x, method="Nelder-Mead", options=dict(maxfev=E - len(curve), initial_simplex=x + np.vstack([np.zeros(n), 0.5 * np.eye(n) * r.choice([-1, 1], n)]))); x = r.normal(size=n)
    return float(np.mean([curve[a] for a in (99, 199, 399)]))


def exam(split, chunk, method, src=None, u=None, opts=None):
    T = tasks(split, chunk)
    if src is None: return [external(method, T, i, 1000 * chunk + i, opts) for i in range(len(T[0]))]
    ns, D, run, score, curves = build(src, boundscheck=True)
    return curves(np.zeros(D) if u is None else np.array(u, float), *T, E, 1000 * chunk)[:, [11, 24, 49]].mean(1).tolist()
