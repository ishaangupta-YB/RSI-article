"""Final exam. The champion, the program it came from, and standard optimizers, on families, sizes and real problems nobody trained on."""
import json, sys
from pathlib import Path
import numpy as np
R0 = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R0))
from tabletop import farm
from tabletop.holdout import SPLITS, external, tasks
from tabletop.realtasks import TASKS
from tabletop.opt_v0 import SOURCE

if __name__ == "__main__":
    st = json.loads((R0 / "results/evolve/state.json").read_text())["champ"]
    tr = [json.loads(l) for l in open(R0 / "results/evolve/trace.jsonl")]
    v0u = [t for t in tr if t["event"] == "selftune" and t["key"] == "v0"][-1]["u"]
    # CMA-ES gets tuned too, on the training families, so that tuning is not our private advantage
    grid = [dict(sigma=s, pop=p) for s in (0.25, 0.5, 1.0, 2.0) for p in (None, 6, 16)]
    T = [tasks("train", c) for c in range(500, 505)]
    sc = [np.mean([external("cma-es", t, i, i, g) for t in T for i in range(20)]) for g in grid]; best = grid[int(np.argmin(sc))]
    print("cma-es tuned:", best, round(-min(sc), 3), "default", round(-sc[grid.index(dict(sigma=0.5, pop=None))], 3), flush=True)
    M = {"v0": dict(method="v0", src=SOURCE), "v0 self-tuned": dict(method="v0", src=SOURCE, u=v0u), "cma-es": dict(method="cma-es"), "cma-es tuned": dict(method="cma-es", opts=best),
         "random": dict(method="random"), "nelder-mead": dict(method="nelder-mead"), "tpe": dict(method="tpe")}
    if st["key"] != "v0": M["champion"] = dict(method="champion", src=st["src"], u=st["u"]); M["champion untuned"] = dict(method="champion", src=st["src"])
    farm.REMOTE_PROCS = 1; farm.PIP = "cma optuna scipy scikit-learn"; sb = int(sys.argv[1])
    J = [dict(id=f"{sp}|{m}|{c}", mod="holdout", fn="exam", args=dict(split=sp, chunk=c, **a)) for sp in SPLITS for c in range(10) for m, a in M.items()]
    r = farm.run(J, "results/exam_synthetic.jsonl", sandboxes=sb, local_procs=4)
    J = [dict(id=f"{t}|{m}|{s}", mod="realtasks", fn="one", args=dict(task=t, method=a["method"], src=a.get("src"), u=a.get("u"), seeds=list(range(s, s + 5)))) for t in TASKS for s in range(0, 20, 5) for m, a in M.items() if m != "cma-es tuned"]
    q = farm.run(J, "results/exam_real.jsonl", sandboxes=sb, local_procs=4)
    print("champion:", st["key"])
    for sp in SPLITS: print(sp, {m: round(-float(np.mean([r[f"{sp}|{m}|{c}"] for c in range(10)])), 2) for m in M})
    for t in TASKS: print(t, {m: round(float(np.mean([x[2] for s in range(0, 20, 5) for x in q[f"{t}|{m}|{s}"]["runs"]])), 4) for m in M if m != "cma-es tuned"})
