"""Freeze the forecast. Reads ONLY discovery data (seeds 0-15) and writes results/forecast.json.
Must be committed before experiments/confirm.py is run on seeds 100+."""
import sys, json
from pathlib import Path
import numpy as np
from scipy.optimize import curve_fit
R0 = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R0)); sys.path.insert(0, str(R0 / "experiments"))
from tabletop import farm, assay
from compare_laws import fit, mu
WORLDS, GENS, B = (0.007, 0.015, 0.03, 0.06, 0.15), 30, 300
def sim(law, t, p0, arm, gens=GENS):
    p = [p0]
    for _ in range(gens):
        x = np.array([[0, p[-1] if arm == "recursive" else p0, p[-1], 80, 0]])
        p.append(p[-1] + min(float(mu(law, t, x)[0]), 1.5))
    return np.array(p)
if __name__ == "__main__":
    T, L = farm.load(R0 / "results/transplant.jsonl"), farm.load(R0 / "results/discovery_lineages.jsonl")
    out = {}
    for G in WORLDS:
        R = assay.rows([T[k] for k in sorted(T) if k.startswith(f"T_{G}_")]); ids = np.unique(R[:, 0]); g = {i: R[R[:, 0] == i] for i in ids}
        P = np.array([L[f"L_{G}_{s}"]["p"] for s in range(16)]); p0 = P[:, 0].mean(); r = np.random.default_rng(1); d = {}
        for law in ("constant", "headroom"):
            ts = [fit(law, R)] + [fit(law, np.vstack([g[i] for i in r.choice(ids, len(ids))])) for _ in range(B)]
            S = np.array([[sim(law, t, p0, a) for a in ("recursive", "frozen")] for t in ts])
            adv = S[:, 0] - S[:, 1]; ph = np.array([t[1] for t in ts])
            bt = np.array([t[2] for t in ts]) if law == "constant" else None
            q = lambda x: [float(v) for v in np.percentile(x[1:], [5, 95])]
            d[law] = dict(theta=ts[0].tolist(), phi90=q(ph), adv10=float(adv[0, 10]), adv30=float(adv[0, 30]), adv30_90=q(adv[:, 30]),
                          p10=float(S[0, 0, 10]), p30=float(S[0, 0, 30]), p30_90=q(S[:, 0, 30]))
            if bt is not None: d[law].update(ratio=float(ph[0] / bt[0]), ratio90=q(ph / bt))
        # rival with no theory: extend the learning curve of gens 1-10
        x = np.arange(1, 11); m = P.mean(0)
        c = curve_fit(lambda x, a, b, k: a - b * x ** -k, x, m[1:], p0=[2.2, .5, .5], bounds=([1, 0, .05], [6, 5, 3]))[0]
        d["curve"] = dict(p30=float(c[0] - c[1] * 30 ** -c[2])); d["last"] = dict(p30=float(m[10])); d["observed_p10"] = float(m[10])
        out[G] = d
        print(G, json.dumps({k: ({a: np.round(b, 3).tolist() for a, b in v.items() if a != "theta"} if isinstance(v, dict) else round(v, 3)) for k, v in d.items()}), flush=True)
    json.dump(out, open(R0 / "results/forecast.json", "w"), indent=1)
