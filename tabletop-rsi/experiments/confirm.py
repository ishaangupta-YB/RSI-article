"""Confirmation runs on seeds no one has looked at. PREREGISTRATION.md must be committed first."""
import subprocess, sys, time, json
from pathlib import Path
R0 = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R0))
from tabletop import farm
WORLDS = (0.007, 0.015, 0.03, 0.06, 0.15)
if __name__ == "__main__":
    log = subprocess.run(["git", "log", "--oneline", "--", "PREREGISTRATION.md", "results/forecast.json"], cwd=R0, capture_output=True, text=True).stdout
    assert log.strip(), "commit the forecast first"
    print("forecast commit:", log.splitlines()[0], flush=True)
    sb, t = int(sys.argv[1]), time.time()
    for arms, lo, hi in ((("recursive", "frozen"), 100, 116), (("recursive", "frozen"), 116, 132), (("recursive", "frozen"), 132, 148),
                         (("recursive", "frozen"), 148, 164), (("scrambled", "ungated"), 100, 116), (("scrambled", "ungated"), 116, 132)):
        J = [dict(id=f"C_{G}_{a}_{s}", mod="loop", fn="lineage", args=dict(G=G, arm=a, seed=s, gens=30)) for G in WORLDS for a in arms for s in range(lo, hi)]
        r = farm.run(J, "results/confirm.jsonl", sandboxes=sb, local_procs=2); print(arms, hi, len(r), round(time.time() - t), flush=True)
    idx = [json.loads(l) for l in open(R0 / "results/inventions/foreign_set.jsonl")]
    J = [dict(id=f"F_{G}_{d['key']}", mod="loop", fn="foreign", args=dict(G=G, source=(R0 / f"results/inventions/{d['key']}.py").read_text(),
              tuners=[(s, g, r[f"C_{G}_recursive_{s}"]["genomes"][g]) for s in range(100, 116) for g in (0, 5, 10, 30)])) for d in idx for G in WORLDS]
    r2 = farm.run(J, "results/foreign.jsonl", sandboxes=sb, local_procs=2); print("foreign", len(r2), round(time.time() - t), flush=True)
    J = [dict(id=f"O_{G}_{s}", mod="loop", fn="oneshot", args=dict(G=G, seed=s)) for G in WORLDS for s in range(100, 116)]
    r3 = farm.run(J, "results/oneshot.jsonl", sandboxes=sb, local_procs=2); print("oneshot", len(r3), round(time.time() - t), flush=True)
