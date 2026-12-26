"""Which law describes the transplant data? Leave-lineages-out error, plus simulated power for the forecast.

constant: gain = exp(a + phi pg - bet ps) k^lam            (Jones et al. form)
headroom: gain = exp(a + phi pg) max(P - ps, 0)^eta k^lam   (a ceiling P that no improver can pass)
frontier: constant with phi = 0                            (the improver does not matter)
"""
import sys, json
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
R0 = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R0))
from tabletop import farm, assay
C = assay.C
def mu(law, t, R):
    pg, ps, lk = R[:, 1] - C, R[:, 2], np.log(R[:, 3] / 80)
    if law == "constant": z = t[0] + t[1] * pg - t[2] * (ps - C) + t[3] * lk
    elif law == "frontier": z = t[0] - t[1] * (ps - C) + t[2] * lk
    else: z = t[0] + t[1] * pg + t[2] * np.log(np.maximum(t[4] - ps, 1e-3)) + t[3] * lk
    return np.exp(np.clip(z, -20, 5))
START = dict(constant=[-3, 0, 4, .3], frontier=[-3, 4, .3], headroom=[-1, 0, 2, .3, 2.6])
def fit(law, R):
    lb = [-np.inf] * len(START[law]); ub = [np.inf] * len(START[law])
    if law == "headroom": lb[4], ub[4] = 2.0, 4.0
    return least_squares(lambda t: mu(law, t, R) - R[:, 4], START[law], bounds=(lb, ub)).x
if __name__ == "__main__":
    T = farm.load(R0 / "results/transplant.jsonl")
    out = {}
    for G in (0.007, 0.015, 0.03, 0.06, 0.15):
        R = assay.rows([T[k] for k in sorted(T) if k.startswith(f"T_{G}_")]); ids = np.unique(R[:, 0]); d = {}
        for law in START:
            e = []
            for f in range(8):
                te = np.isin(R[:, 0], ids[f::8]); t = fit(law, R[~te]); e.append(((mu(law, t, R[te]) - R[te][:, 4]) ** 2).mean())
            d[law] = dict(rmse=float(np.sqrt(np.mean(e))), theta=fit(law, R).round(3).tolist())
        out[G] = d
        print(G, {k: (round(v["rmse"], 4), v["theta"]) for k, v in d.items()}, flush=True)
    json.dump(out, open(R0 / "results/laws.json", "w"), indent=1)
