"""Problems from real data that nothing in the loop has seen, and the baselines to beat. All are minimised from a default start at 0."""
import warnings
import numpy as np
from sklearn import datasets
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_score
from sklearn.svm import SVC, SVR
from sklearn.preprocessing import StandardScaler, scale
from sklearn.pipeline import make_pipeline
from .core import build
warnings.filterwarnings("ignore")
clip = lambda x, a=-6, b=6: np.clip(x, a, b)


def _svc(name, m=None):
    X, y = getattr(datasets, "load_" + name)(return_X_y=True)
    if m: i = np.random.default_rng(0).permutation(len(y))[:m]; X, y = X[i], y[i]
    cv = StratifiedKFold(3, shuffle=True, random_state=0)
    return 2, lambda x: 1 - cross_val_score(make_pipeline(StandardScaler(), SVC(C=10 ** clip(x[0], -4, 4), gamma=10 ** clip(x[1] - 1, -6, 2))), X, y, cv=cv).mean()


def _ard(name):
    """Kernel ridge regression with one length scale per input: dimension = inputs + 1."""
    X, y = getattr(datasets, "load_" + name)(return_X_y=True); X = scale(X)[:240]; Y = np.eye(3)[y[:240]] if name == "wine" else scale(y)[:240, None]
    folds = [(a, b) for a, b in KFold(4, shuffle=True, random_state=0).split(X)]
    def f(x):
        Z = X * np.exp(clip(x[:-1])) / np.sqrt(X.shape[1]); q = (Z ** 2).sum(1); D = np.maximum(q[:, None] + q[None] - 2 * Z @ Z.T, 0); K = np.exp(-D / 2); lam = 10 ** clip(x[-1] - 1, -6, 4)
        return np.mean([((K[np.ix_(b, a)] @ np.linalg.solve(K[np.ix_(a, a)] + lam * np.eye(len(a)), Y[a]) - Y[b]) ** 2).mean() for a, b in folds])
    return X.shape[1] + 1, f


def _svr():
    X, y = datasets.load_diabetes(return_X_y=True); cv = KFold(3, shuffle=True, random_state=0); y = scale(y)
    return 3, lambda x: -cross_val_score(make_pipeline(StandardScaler(), SVR(C=10 ** clip(x[0], -4, 3), gamma=10 ** clip(x[1] - 1, -6, 2), epsilon=10 ** clip(x[2] - 1, -4, 1))), X, y, cv=cv, scoring="neg_mean_squared_error").mean()


def _net(name, h):
    """Train a tiny neural network by search on its weights."""
    X, y = getattr(datasets, "load_" + name)(return_X_y=True); X = scale(X); p, k = X.shape[1], len(set(y)); n = (p + 1) * h + (h + 1) * k
    def f(w):
        A = w[:(p + 1) * h].reshape(p + 1, h); B = w[(p + 1) * h:].reshape(h + 1, k); H = np.tanh(X @ A[:-1] + A[-1]); O = H @ B[:-1] + B[-1]
        O = O - O.max(1, keepdims=True); return float(-(O[np.arange(len(y)), y] - np.log(np.exp(O).sum(1))).mean() + 1e-3 * (w ** 2).mean())
    return n, f


TASKS = {"svc cancer": lambda: _svc("breast_cancer"), "svc wine": lambda: _svc("wine"), "svc digits": lambda: _svc("digits", 400), "svr diabetes": _svr,
         "ard diabetes": lambda: _ard("diabetes"), "ard wine": lambda: _ard("wine"), "net iris": lambda: _net("iris", 3), "net wine": lambda: _net("wine", 2)}


def minimize(src, u, f, n, budget, seed):
    """Run a compiled improver on a Python function. Returns best so far after every evaluation."""
    ns, D, *_ = _built(src); u = np.zeros(D) if u is None else np.array(u, float)
    S, X, F, x0 = np.zeros(4096), np.zeros((8, n)), np.zeros(8), np.zeros(n); _seed(seed); ns["init"](S, n, 8, x0, u); best, out = f(x0), []
    for _ in range(budget // 8):
        ns["ask"](S, n, 8, u, X)
        for i in range(8): F[i] = f(X[i]) if np.isfinite(X[i]).all() else 1e9; best = min(best, F[i]); out.append(best)
        ns["tell"](S, n, 8, u, X, F, np.argsort(F))
    return out


_cache = {}
def _built(src):
    if src not in _cache: _cache[src] = build(src, boundscheck=True)
    return _cache[src]
from numba import njit
@njit
def _seed(s): np.random.seed(s)


def baseline(name, f, n, budget, seed):
    out, best = [], [f(np.zeros(n))]
    def g(x): v = f(np.asarray(x)); best[0] = min(best[0], v); out.append(best[0]); return v
    if name == "random":
        r = np.random.default_rng(seed)
        for _ in range(budget): g(r.normal(size=n) * 1.5)
    elif name == "cma-es":
        import cma
        while len(out) < budget:
            es = cma.CMAEvolutionStrategy(np.zeros(n), 0.5, dict(seed=seed + 1 + len(out), verbose=-9, maxfevals=budget - len(out)))
            while not es.stop() and len(out) < budget: X = es.ask(); es.tell(X, [g(x) for x in X])
    elif name == "tpe":
        import optuna; optuna.logging.set_verbosity(optuna.logging.ERROR)
        s = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=seed, multivariate=True)); s.enqueue_trial({str(i): 0.0 for i in range(n)}); s.optimize(lambda t: g([t.suggest_float(str(i), -4, 4) for i in range(n)]), n_trials=budget)
    elif name == "nelder-mead":
        from scipy.optimize import minimize as m
        r = np.random.default_rng(seed); x = np.zeros(n)
        while len(out) < budget: m(g, x, method="Nelder-Mead", options=dict(maxfev=budget - len(out), initial_simplex=x + np.vstack([np.zeros(n), 0.5 * np.eye(n) * r.choice([-1, 1], n)]))); x = r.normal(size=n)
    return out[:budget]


def one(task, method, src=None, u=None, seeds=(0,), budget=200):
    n, f = TASKS[task]()
    return dict(task=task, method=method, n=n, f0=float(f(np.zeros(n))),
                runs=[[float(c[i]) for i in (49, 99, 199)] for s in seeds for c in [minimize(src, u, f, n, budget, s) if src else baseline(method, f, n, budget, s)]])
