"""The final exam. Every final version, once, on sealed kinds, and on fresh tasks of the judge and open kinds."""
import argparse, json, sys, warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
warnings.filterwarnings("ignore")
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from lab import fleet, jail, loop, models, tasks
SETS = dict(sealed=(40_000, 12), judge=(41_000, 5), open=(42_000, 4))
if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--servers", type=int, default=10); a.add_argument("--only", default=""); a = a.parse_args(); out = R / "results/exam.jsonl"
    done = {(d["version"], d["set"]) for d in map(json.loads, open(out))} if out.exists() else set()
    V = {loop.sha(loop.V0), loop.sha((R / "seed/coder.py").read_text())} | ({v for v in a.only.split(",") if v} or {json.loads(l)["final"] for l in open(R / "results/lines.jsonl")}); loop.keep(loop.V0); loop.keep((R / "seed/coder.py").read_text())
    small = models.Small(); k = fleet.Keeper(small, a.servers); J = [(v, s) for s in SETS for v in sorted(V) if (v, s) not in done]; print(len(V), "versions,", len(J), "jobs", flush=True)

    def one(j):
        v, s = j; T = tasks.make(s, *SETS[s]); r = jail.solve((R / f"results/versions/{v}.py").read_text(encoding="utf-8"), T, small)
        fam = {}
        for t, x in zip(T, r): fam.setdefault(t["family"], []).append(int(x["correct"]))
        return dict(version=v, set=s, n=len(T), acc=sum(x["correct"] for x in r) / len(T), right="".join(str(int(x["correct"])) for x in r), crashed=sum(x["error"] is not None for x in r), calls=sum(x["calls"] for x in r), family={f: sum(c) for f, c in fam.items()})
    with ThreadPoolExecutor(20) as ex:
        for i, d in enumerate(ex.map(one, J)):
            with open(out, "a") as f: f.write(json.dumps(d) + "\n")
            if i % 20 == 0: print(i + 1, d["version"], d["set"], round(d["acc"], 3), flush=True)
    k.on = False
