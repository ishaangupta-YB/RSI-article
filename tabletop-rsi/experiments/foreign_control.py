"""EXPLORATORY control for the surprise in H5. If a SHUFFLED generation 10 improver helps foreign programs as much, the gain was not learned."""
import json, sys
from pathlib import Path
import numpy as np
R0 = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R0))
from tabletop import farm
if __name__ == "__main__":
    C, F = farm.load(R0 / "results/confirm.jsonl"), farm.load(R0 / "results/foreign.jsonl")
    idx = [json.loads(l)["key"] for l in open(R0 / "results/inventions/foreign_set.jsonl")]
    sh = lambda s, u: np.array(u)[np.random.default_rng(20_000 + s).permutation(len(u))].tolist()
    J = [dict(id=f"S_{G}_{k}", mod="loop", fn="foreign", args=dict(G=G, source=(R0 / f"results/inventions/{k}.py").read_text(),
         tuners=[(s, 10, sh(s, C[f"C_{G}_recursive_{s}"]["genomes"][10])) for s in range(100, 116)])) for G in (0.15, 0.06) for k in idx]
    S = farm.run(J, "results/foreign_shuffled.jsonl", sandboxes=int(sys.argv[1]), local_procs=2); out = {}; r = np.random.default_rng(0)
    for G in (0.06, 0.15):
        g = lambda D, p, a: np.array([[next(c["gain"] for c in D[f"{p}_{G}_{k}"]["cells"] if (c["seed"], c["g"]) == (s, a)) for s in range(100, 116)] for k in idx])
        n, e, h = g(F, "F", 0), g(F, "F", 10), g(S, "S", 10)
        def ci(B): x = [B[r.integers(0, 13, 13)][:, r.integers(0, 16, 16)].mean() for _ in range(4000)]; return [round(float(v), 4) for v in (B.mean(), *np.percentile(x, [2.5, 97.5]))]
        out[G] = dict(naive=round(float(n.mean()), 4), evolved=round(float(e.mean()), 4), shuffled=round(float(h.mean()), 4), evolved_minus_naive=ci(e - n), shuffled_minus_naive=ci(h - n), evolved_minus_shuffled=ci(e - h), programs_where_evolved_beats_naive=int(((e - n).mean(1) > 0).sum()))
    json.dump(out, open(R0 / "results/foreign_control.json", "w"), indent=1); print(json.dumps(out, indent=1))
