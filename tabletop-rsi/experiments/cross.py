"""Does the champion improve other programs better than the original? See PREREGISTRATION_2.md."""
import json, subprocess, sys
from pathlib import Path
import numpy as np
R0 = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R0))
from tabletop import farm
from tabletop.opt_v0 import SOURCE
if __name__ == "__main__":
    assert subprocess.run(["git", "log", "--oneline", "--", "PREREGISTRATION_2.md"], cwd=R0, capture_output=True, text=True).stdout.strip(), "commit the prediction first"
    tr = [json.loads(l) for l in open(R0 / "results/evolve/trace.jsonl")]
    ch = json.loads((R0 / "results/evolve/state.json").read_text())["champ"]
    v0u = [t for t in tr if t["event"] == "selftune" and t["key"] == "v0"][-1]["u"]
    T = [("original", SOURCE, None), ("self-tuned", SOURCE, v0u), ("champion", ch["src"], ch["u"])]
    rnd = {t["key"]: t["round"] for t in tr if t["event"] == "candidate" and "p_raw" in t}; keys = [k for k in rnd if k != ch["key"]]
    path = R0 / "results/cross.jsonl"; done = {(j.split("_")[1], c["tuner"], c["seed"]) for j, v in farm.load(path).items() for c in v["cells"]}
    J = []                                                         # one job is one tuner on one program, all missing seeds, so it compiles once
    for k in keys:
        for t in T:
            m = [s for s in range(8) if (k, t[0], s) not in done]
            if m: J.append(dict(id=f"Z_{k}_{t[0]}_{m[0]}{len(m)}", mod="tune", fn="cross", args=dict(target=(R0 / f"results/inventions/{k}.py").read_text(), tuners=[t], seeds=m)))
    print(len(J), "jobs", flush=True)
    r = farm.run(J, path, local_procs=int(sys.argv[1]))
    ix = {n: i for i, (n, *_) in enumerate(T)}; out = {}
    for K in (80, 240):
        A = np.full((len(keys), 8, 3), np.nan)
        for i, k in enumerate(keys):
            for j, v in r.items():
                if j.split("_")[1] == k:
                    for c in v["cells"]:
                        if c["K"] == K: A[i, c["seed"], ix[c["tuner"]]] = c["gain"]
        assert np.isfinite(A).all(); g = np.random.default_rng(0)
        def ci(B): x = [B[g.integers(0, len(B), len(B))][:, g.integers(0, 8, 8)].mean() for _ in range(4000)]; return [round(float(v), 4) for v in (B.mean(), *np.percentile(x, [2.5, 97.5]))]
        r1 = np.array([rnd[k] == 1 for k in keys])
        out[K] = dict(programs=len(keys), mean_gain={n: round(float(A[..., i].mean()), 4) for n, i in ix.items()}, **{f"{a} minus {b}": dict(all=ci(A[..., ix[a]] - A[..., ix[b]]), round1=ci((A[..., ix[a]] - A[..., ix[b]])[r1]), later=ci((A[..., ix[a]] - A[..., ix[b]])[~r1]))
                      for a, b in (("champion", "original"), ("self-tuned", "original"), ("champion", "self-tuned"))})
    out["champion"] = ch["key"]; json.dump(out, open(R0 / "results/cross_verdict.json", "w"), indent=1); print(json.dumps(out, indent=1))
