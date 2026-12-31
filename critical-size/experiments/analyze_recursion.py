"""Scores PREREGISTRATION_3.md."""
import json
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parents[1]; rng = np.random.default_rng(0); rows = lambda f: [json.loads(l) for l in open(R / "results" / f)]


def main():
    E = {d["version"]: d["acc"] for d in rows("exam.jsonl") if d["set"] == "sealed2"}; G = {}
    for l in rows("lines_recursion.jsonl"): G.setdefault(l["brain"], {}).setdefault(l["arm"], {})[l["rep"]] = E[l["final"]]
    D = {b: {a: np.array([v for r, v in sorted(g[a].items()) if r in g["judged"] and r in g["frozen"]]) for a in ("judged", "frozen")} for b, g in G.items() if len(g) == 2}; D = {b: g for b, g in D.items() if len(g["judged"])}
    m = lambda X: np.mean([g["judged"].mean() - g["frozen"].mean() for g in X.values()]); d = m(D)
    boot = [m({b: {a: v[rng.integers(0, len(v), len(v))] for a, v in g.items()} for b, g in D.items()}) for _ in range(20000)]; perm = []
    for _ in range(20000):
        X = {}
        for b, g in D.items(): z = rng.permutation(np.concatenate([g["judged"], g["frozen"]])); n = len(g["judged"]); X[b] = dict(judged=z[:n], frozen=z[n:])
        perm.append(m(X))
    q = np.percentile(boot, [2.5, 97.5]); out = dict(lines=int(sum(len(v) for g in D.values() for v in g.values())), judged_minus_frozen=[round(float(v), 4) for v in (d, *q)], p=round(float(np.mean(np.abs(perm) >= abs(d) - 1e-12)), 4), by_brain={b.split("/")[-1]: {a: [round(float(x), 3) for x in v] for a, v in g.items()} for b, g in D.items()}, paid=bool(q[0] > 0))
    (R / "results/verdict_recursion.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))


if __name__ == "__main__": main()
