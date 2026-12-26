"""EXPLORATORY, prompted by the failed H5 prediction. The production function assumes improver quality and frontier act separately.
Do they? Compare the improver effect (generation 10 improver minus original improver) at the first and last frontier of the swap grid,
then relate the same effect on foreign programs to how good each program already was."""
import json, sys
from pathlib import Path
import numpy as np
from scipy import stats
R0 = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R0))
from tabletop import farm
T, F = farm.load(R0 / "results/transplant.jsonl"), farm.load(R0 / "results/foreign.jsonl"); out = {}
ci = lambda x: [round(float(v), 4) for v in (np.mean(x), *stats.t.interval(.95, len(x) - 1, np.mean(x), stats.sem(x)))]
for G in (0.007, 0.015, 0.03, 0.06, 0.15):
    A = np.array([[[next(c["gain"] for c in T[k]["cells"] if (c["g"], c["s"], c["K"]) == (g, s, 80)) for s in range(4)] for g in range(4)] for k in sorted(T) if k.startswith(f"T_{G}_")])
    e = A[:, 3] - A[:, 0]
    d = dict(lineages=len(A), naive_gain_by_frontier=A[:, 0].mean(0).round(4).tolist(), evolved_gain_by_frontier=A[:, 3].mean(0).round(4).tolist(),
             effect_by_frontier=[ci(e[:, s]) for s in range(4)], interaction_last_minus_first=ci(e[:, 3] - e[:, 0]))
    ks = [k for k in F if k.startswith(f"F_{G}_")]
    p0 = [F[k]["p0"] for k in ks]; g = lambda k, a: np.mean([c["gain"] for c in F[k]["cells"] if c["g"] == a])
    d["foreign_p0_gain0_gain10"] = sorted([round(p, 2), round(g(k, 0), 3), round(g(k, 10), 3), F[k]["D"]] for p, k in zip(p0, ks)); out[G] = d
json.dump(out, open(R0 / "results/interaction.json", "w"), indent=1)
for G, d in out.items(): print(G, "naive", d["naive_gain_by_frontier"], "evolved", d["evolved_gain_by_frontier"], "\n   effect", d["effect_by_frontier"], "\n   interaction", d["interaction_last_minus_first"])
print("foreign 0.15", out[0.15]["foreign_p0_gain0_gain10"]); print("foreign 0.03", out[0.03]["foreign_p0_gain0_gain10"])
