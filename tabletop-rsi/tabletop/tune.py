"""One program tunes another. Runs in its own process because the programs come from language models.
stdin: {tuner:{src,u}, target:{src,u}, gens, K, seed}  stdout: tuned genome plus a trace."""
import json, sys
import numpy as np
from .core import world, make_tasks, build_selfapply, per_task
from .loop import E, M_SEARCH, gate, truth
G = 0.15


def tune(tuner, target, gens=4, K=80, seed=0):
    a, b = world(G, tuner["src"], boundscheck=True), world(G, target["src"], boundscheck=True)
    same = tuner["src"] == target["src"]
    imp = a["improve"] if same else build_selfapply(a["ns"], b["score"], boundscheck=True)
    ut = np.zeros(a["D"]) if tuner["u"] is None else np.array(tuner["u"], float)
    u = np.zeros(b["D"]) if target["u"] is None else np.array(target["u"], float)
    p, acc = [truth(b, u, salt=5)], []
    for g in range(gens):
        sd = 8_000_000_000 + 1000 * seed + g
        path, _ = imp(ut, u, K, *make_tasks(M_SEARCH, sd), E, sd % (2**31 - 1))
        ok = gate(b, path[-1], u, sd)
        acc.append(ok)
        if ok:
            u = path[-1].copy()
            if same and tuner["u"] is not None and tuner.get("follow", True):
                ut = u                      # self-application: the next round uses the improved self
        p.append(truth(b, u, salt=5))
    return dict(u=u.tolist(), p=p, accepted=acc)


def duel(a, b, seed, M=1000):
    """Paired t statistic of a over b on fresh tasks. Positive means a is better."""
    T = make_tasks(M, 9_000_000_000 + seed)
    s = [per_task(w, np.zeros(w["D"]) if x["u"] is None else np.array(x["u"], float), T, E, seed)
         for x in (a, b) for w in [world(G, x["src"], boundscheck=True)]]
    d = s[1] - s[0]
    return dict(t=float(d.mean() / (d.std(ddof=1) / np.sqrt(M) + 1e-12)), pa=float(-s[0].mean()), pb=float(-s[1].mean()),
                by_family=[[float(-x[T[0] == k].mean()) for k in range(5)] for x in s])


def cross(target, tuners, seeds, Ks=(80, 240)):
    """Several tuners, one target program, same task draws. True gain over the target's own defaults."""
    b = world(G, target, boundscheck=True)
    u0, out = np.zeros(b["D"]), []
    base = truth(b, u0, salt=6)
    for name, src, u in tuners:
        a = world(G, src, boundscheck=True)
        imp = a["improve"] if src == target else build_selfapply(a["ns"], b["score"], boundscheck=True)
        ut = np.zeros(a["D"]) if u is None else np.array(u, float)
        for s in seeds:
            sd = 8_500_000_000 + 1000 * s
            path, _ = imp(ut, u0, max(Ks), *make_tasks(M_SEARCH, sd), E, sd % (2**31 - 1))
            out += [dict(tuner=name, seed=s, K=K, gain=truth(b, path[K // 8 - 1], salt=6) - base) for K in Ks]
    return dict(p0=base, D=b["D"], cells=out)


if __name__ == "__main__":
    j = json.load(sys.stdin)
    f = j.pop("fn")
    print(json.dumps(dict(tune=tune, duel=duel)[f](**j)))
