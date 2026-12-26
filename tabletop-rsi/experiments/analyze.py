"""Score every prediction in PREREGISTRATION.md. Written before any confirmation result was read."""
import sys, json
from pathlib import Path
import numpy as np
from scipy import stats
R0 = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R0)); sys.path.insert(0, str(R0 / "experiments"))
from tabletop import farm
from forecast import sim
W = (0.007, 0.015, 0.03, 0.06, 0.15)
C, F, O = (farm.load(R0 / f"results/{x}.jsonl") for x in ("confirm", "foreign", "oneshot"))
FC = json.load(open(R0 / "results/forecast.json"))
def P(G, a, n, k="p"): return np.array([C[f"C_{G}_{a}_{s}"][k] for s in range(100, 100 + n)])
def ci(x): m, s = x.mean(), stats.sem(x); h = stats.t.ppf(.975, len(x) - 1) * s; return [round(float(v), 4) for v in (m, m - h, m + h)]
rmse = lambda a, b: float(np.sqrt(np.mean((np.array(a) - np.array(b)) ** 2)))
out = {}
# H1
out["H1"] = {G: dict(early=float(np.diff(P(G, "recursive", 64).mean(0))[:5].mean()), late=float(np.diff(P(G, "recursive", 64).mean(0))[15:].mean())) for G in W}
out["H1_pass"] = all(v["late"] < v["early"] for v in out["H1"].values())
# H2, H3
adv = {G: P(G, "recursive", 64)[:, 1:].mean(1) - P(G, "frozen", 64)[:, 1:].mean(1) for G in W}
out["advantage"] = {G: ci(adv[G]) for G in W}
out["advantage_gen30"] = {G: ci(P(G, "recursive", 64)[:, -1] - P(G, "frozen", 64)[:, -1]) for G in W}
want = {0.007: -1, 0.03: 1, 0.15: -1}
p = {G: float(stats.ttest_1samp(s * adv[G], 0, alternative="greater").pvalue) for G, s in want.items()}
o = sorted(p, key=p.get); holm, m = {}, 0
for i, G in enumerate(o): m = max(m, min(1, p[G] * (3 - i))); holm[G] = m
out["H2_holm_p"] = holm; out["H2_pass"] = {G: holm[G] < .05 for G in holm}
pred = {l: [float((sim(l, FC[str(G)][l]["theta"], FC[str(G)]["constant"].get("p0", 1.33), "recursive") - sim(l, FC[str(G)][l]["theta"], 1.33, "frozen"))[1:].mean()) for G in W] for l in ("constant", "headroom")}
pred["zero"] = [0.0] * 5; ob = [adv[G].mean() for G in W]
out["H3_rmse"] = {k: rmse(v, ob) for k, v in pred.items()}; out["H3_pred"] = pred
# H4
ob = [float(P(G, "recursive", 64)[:, -1].mean()) for G in W]
out["H4_observed"] = ob; out["H4_rmse"] = {k: rmse([FC[str(G)][k]["p30"] for G in W], ob) for k in ("constant", "headroom", "curve", "last")}
out["H4_pred"] = {k: [FC[str(G)][k]["p30"] for G in W] for k in ("constant", "headroom", "curve", "last")}
# H5 two-way bootstrap over programs and seeds
r = np.random.default_rng(0); out["H5"] = {}
for G in W:
    ks = [k for k in F if k.startswith(f"F_{G}_")]
    A = np.array([[[next(c["gain"] for c in F[k]["cells"] if c["seed"] == s and c["g"] == g) for g in (0, 5, 10, 30)] for s in range(100, 116)] for k in ks])
    D = A - A[..., :1]
    B = np.array([D[r.integers(0, len(ks), len(ks))][:, r.integers(0, 16, 16)].mean((0, 1)) for _ in range(4000)])
    out["H5"][G] = dict(programs=len(ks), gain_naive=float(A[..., 0].mean()), diff={g: [float(D[..., i].mean()), *map(float, np.percentile(B[:, i], [2.5, 97.5]))] for i, g in ((1, 5), (2, 10), (3, 30))})
# H6, H7
d = P(0.03, "recursive", 32)[:, 1:].mean(1) - P(0.03, "scrambled", 32)[:, 1:].mean(1)
out["H6"] = dict(ci=ci(d), p=float(stats.ttest_1samp(d, 0, alternative="greater").pvalue))
out["scrambled_all"] = {G: ci(P(G, "recursive", 32)[:, 1:].mean(1) - P(G, "scrambled", 32)[:, 1:].mean(1)) for G in W}
gap = lambda G, a: float((P(G, a, 32, "claimed")[:, -1] - P(G, a, 32)[:, -1]).mean())
out["H7"] = {G: dict(recursive=gap(G, "recursive"), ungated=gap(G, "ungated"), p30_recursive=float(P(G, "recursive", 32)[:, -1].mean()), p30_ungated=float(P(G, "ungated", 32)[:, -1].mean())) for G in W}
out["H7_count"] = sum(v["ungated"] > v["recursive"] for v in out["H7"].values())
out["oneshot"] = {G: dict(p30=ci(np.array([O[f"O_{G}_{s}"]["p"][-1] for s in range(100, 116)])), minus_recursive=ci(np.array([O[f"O_{G}_{s}"]["p"][-1] - C[f"C_{G}_recursive_{s}"]["p"][-1] for s in range(100, 116)]))) for G in W}
json.dump(out, open(R0 / "results/verdict.json", "w"), indent=1); print(json.dumps(out, indent=1))
