"""EXPLORATORY, added after prediction H6 failed. Why does a shuffled improver do as well as the real one?
static: one shuffle, kept for the whole history. scrambled: a new shuffle every generation. Same seeds as the confirmation."""
import json, sys
from pathlib import Path
import numpy as np
from scipy import stats
R0 = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R0))
from tabletop import farm
W = (0.007, 0.015, 0.03, 0.06, 0.15)
if __name__ == "__main__":
    J = [dict(id=f"C_{G}_static_{s}", mod="loop", fn="lineage", args=dict(G=G, arm="static", seed=s, gens=30)) for G in W for s in range(100, 132)]
    r = {**farm.load(R0 / "results/confirm.jsonl"), **farm.run(J, "results/static.jsonl", sandboxes=int(sys.argv[1]), local_procs=1)}
    P = lambda G, a: np.array([r[f"C_{G}_{a}_{s}"]["p"] for s in range(100, 132)])[:, 1:].mean(1); out = {}
    for G in W:
        for a, b in (("scrambled", "frozen"), ("static", "frozen"), ("scrambled", "static"), ("recursive", "static"), ("recursive", "frozen"), ("ungated", "recursive")):
            d = P(G, a) - P(G, b); h = stats.t.ppf(.975, 31) * stats.sem(d); out[f"{G} {a} minus {b}"] = [round(float(x), 4) for x in (d.mean(), d.mean() - h, d.mean() + h)]
    json.dump(out, open(R0 / "results/why_scrambled.json", "w"), indent=1); print("\n".join(f"{k}: {v}" for k, v in out.items()))
