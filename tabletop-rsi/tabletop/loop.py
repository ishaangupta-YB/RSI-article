"""The self-improvement loop, its control arms, and the transplant factorial."""
import numpy as np
from .core import world, make_tasks, per_task, build_selfapply

E = 400            # evaluations an improver gets on a task
M_SEARCH = 64      # tasks behind each evaluation of a genome during search
M_GATE = 200       # fresh tasks the gate uses, never reused
M_TRUE = 1000      # fresh tasks used only to report the truth
ARMS = ("recursive", "frozen", "scrambled", "ungated")


def truth(w, u, salt=0):
    """Capability p = -score on tasks no part of any loop has seen. Higher is better."""
    return -per_task(w, u, make_tasks(M_TRUE, 900_000_000 + salt), E, 77 + salt).mean()


def gate(w, new, old, seed):
    """Paired one-sided test on fresh tasks. Promote only if clearly better (t > 1.645)."""
    T = make_tasks(M_GATE, 500_000_000 + seed)
    d = per_task(w, old, T, E, seed) - per_task(w, new, T, E, seed)
    return bool(d.mean() > 1.645 * d.std(ddof=1) / np.sqrt(M_GATE) and d.mean() > 0)


def step(w, improver, target, K, seed):
    """Run `improver` on `target`'s genome for K evaluations."""
    path, claimed = w["improve"](improver, target, K, *make_tasks(M_SEARCH, seed), E, seed % (2**31 - 1))
    return path, claimed


def lineage(G, arm, seed, gens=20, K=80, source=None):
    """One history. Compute per generation is identical in every arm."""
    w = world(G, source)
    u0 = np.zeros(w["D"])
    u = u0.copy()
    r = np.random.default_rng(10_000 + seed)
    fixed = np.random.default_rng(20_000 + seed).permutation(w["D"])
    p, claims, accepted, genomes = [truth(w, u)], [], [], [u.tolist()]
    for g in range(gens):
        sd = 1_000_000 * (seed + 1) + g          # same task draws for every arm: paired comparison
        imp = {"recursive": u, "ungated": u, "frozen": u0, "scrambled": r.permutation(u), "static": u[fixed]}[arm]
        path, claimed = step(w, imp, u, K, sd)
        ok = arm == "ungated" or gate(w, path[-1], u, sd)
        claims.append(-claimed[-1])
        accepted.append(ok)
        if ok:
            u = path[-1].copy()
        p.append(truth(w, u))
        genomes.append(u.tolist())
    return dict(G=G, arm=arm, seed=seed, p=p, claimed=claims, accepted=accepted, genomes=genomes)


KS = (40, 80, 160, 320)


def transplant(G, seed, snaps, rep=0, source=None):
    """Every improver snapshot g applied to every frontier snapshot s, same task draws within a column."""
    w = world(G, source)
    U = [np.array(x) for x in snaps]
    p = [truth(w, u, salt=1 + rep) for u in U]    # re-scored on tasks not used to choose the snapshot
    out = []
    for s, us in enumerate(U):
        for g, ug in enumerate(U):
            sd = 3_000_000_000 + 10_000 * seed + 100 * rep + s
            path, _ = step(w, ug, us, KS[-1], sd)
            for K in KS:
                new = path[K // 8 - 1]
                gain = truth(w, new, salt=1 + rep) - p[s]
                out.append(dict(g=g, s=s, K=K, pg=p[g], ps=p[s], gain=gain,
                                ok=gate(w, new, us, sd + K)))
    return dict(G=G, seed=seed, rep=rep, p=p, cells=out)


def foreign(G, source, tuners, K=80):
    """Use improvers evolved on the v0 program to tune a DIFFERENT program (one an LLM wrote).

    tuners: list of (lineage seed, generation, genome). Same task draws for every tuner of one lineage seed.
    """
    a, b = world(G), world(G, source)
    imp = build_selfapply(a["ns"], b["score"])
    u0 = np.zeros(b["D"])
    base = truth(b, u0, salt=2)
    out = []
    for s, g, u in tuners:
        sd = 7_000_000_000 + 10_000 * s
        path, _ = imp(np.array(u), u0, K, *make_tasks(M_SEARCH, sd), E, sd % (2**31 - 1))
        out.append(dict(seed=s, g=g, gain=truth(b, path[-1], salt=2) - base, ok=gate(b, path[-1], u0, sd)))
    return dict(G=G, p0=base, D=b["D"], cells=out)


def oneshot(G, seed, gens=30, K=80):
    """No recursion and no restarts: the naive improver runs once with the whole budget."""
    w = world(G)
    u0 = np.zeros(w["D"])
    path, claimed = step(w, u0, u0, K * gens, 1_000_000 * (seed + 1))
    at = [K // 8 * g - 1 for g in (1, 5, 10, 20, 30) if g <= gens]
    return dict(G=G, seed=seed, p=[truth(w, path[i]) for i in at], claimed=[-claimed[i] for i in at])
