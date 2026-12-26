"""Does the estimator recover a feedback ratio we planted? Uses the real design matrix."""
import sys, json, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np
R0 = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R0))
from tabletop import farm, assay
PLANTED = ((-.4, 4), (0, 4), (.5, 4), (5, 4), (.5, 1), (1.5, 1))   # last two pairs of each kind sit either side of ratio 1
def one(a):
    G, phi, bet, seed = a
    T = farm.load(R0 / "results/transplant.jsonl"); R = assay.rows([T[k] for k in sorted(T) if k.startswith(f"T_{G}_")])
    t, _ = assay.bootstrap(R, 0); s = R[:, 4]
    mu = assay.gain(t, R[:, 1], R[:, 2], R[:, 3]); noise = (s - mu).std()
    rng = np.random.default_rng(seed)
    S = assay.synthetic(R, [t[0], phi, bet, .5], noise, rng)
    e, B = assay.bootstrap(S, 80, seed)
    lo, hi = np.percentile(B[:, 1] - B[:, 2], [5, 95])        # sign of phi - beta decides explode or fizzle
    return G, phi, bet, e[1], e[2], np.percentile(B[:, 1], 5) <= phi <= np.percentile(B[:, 1], 95), lo, hi
if __name__ == "__main__":
    worlds = [float(x) for x in sys.argv[1:]] or [0.015, 0.06]
    jobs = [(G, p, b, 1000 * i + int(10 * p) + 10 * b + 50) for G in worlds for p, b in PLANTED for i in range(16)]
    jobs = [(G, p, b, int(s)) for G, p, b, s in jobs]
    with Pool(4) as p: X = p.map(one, jobs, chunksize=4)
    out = []
    for G in worlds:
        for ph, b in PLANTED:
            x = [r for r in X if r[:3] == (G, ph, b)]
            d = dict(G=G, phi=ph, beta=b, phi_hat=np.mean([r[3] for r in x]).round(2), phi_sd=np.std([r[3] for r in x]).round(2),
                     beta_hat=np.mean([r[4] for r in x]).round(2), beta_sd=np.std([r[4] for r in x]).round(2), phi_cover90=np.mean([r[5] for r in x]).round(2),
                     right_side_of_1=np.mean([(r[3] > r[4]) == (ph > b) for r in x]).round(2))
            out.append(d); print({k: float(v) for k, v in d.items()}, flush=True)
    json.dump([{k: float(v) for k, v in d.items()} for d in out], open(R0 / "results/recovery.json", "w"), indent=1)
