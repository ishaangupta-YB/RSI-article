"""The main experiment. Every brain x every way of living x every replicate. Finished lines are skipped, so it can be stopped and restarted."""
import argparse, json, sys, time, warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
warnings.filterwarnings("ignore")
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from lab import fleet, loop, models, tasks


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--out", default="results/lines.jsonl"); a.add_argument("--brains", default=""); a.add_argument("--arms", default="unjudged,judged,frozen"); a.add_argument("--reps", type=int, default=3)
    a.add_argument("--list", default="brains.json"); a.add_argument("--first", type=int, default=0); a.add_argument("--seed", type=int, default=0); a.add_argument("--budget", type=int, default=loop.BUDGET); a.add_argument("--parallel", type=int, default=20); a.add_argument("--urls", default=""); a.add_argument("--rpm", type=float, default=19); a.add_argument("--places", type=int, default=4); a.add_argument("--cache", default="results/small_cache.sqlite")
    a = a.parse_args(); out = R / a.out; out.parent.mkdir(exist_ok=True); trace = out.with_suffix(".trace.jsonl")
    done = {(d["brain"], d["arm"], d["rep"]) for d in map(json.loads, open(out))} if out.exists() else set()
    small = models.Small(a.urls.split(",") if a.urls else (), cache=R / a.cache); big = models.Big(local="http://127.0.0.1:8099", ledger=out.with_suffix(".ledger.jsonl"), rpm=a.rpm, places=a.places); k = fleet.Follow(small)
    names = [b["id"] for b in json.loads((R / a.list).read_text()) if not a.brains or b["name"] in a.brains.split(",")]
    J = [(b, m, r) for b in names for r in range(a.first, a.first + a.reps) for m in a.arms.split(",") if (b, m, r) not in done]      # brain by brain, so its model stays awake
    for s in ("open", "judge"): tasks.make(s, 1, 1)                      # import the task library before threads start
    past = {}
    if trace.exists():
        for d in map(json.loads, open(trace)): past.setdefault(d["line"], []).append({k: v for k, v in d.items() if k not in ("line", "time")})
    lk = __import__("threading").Lock()

    def log(d):
        with lk, open(trace, "a") as f: f.write(json.dumps(dict(time=time.strftime("%H:%M:%S", time.gmtime()), **d)) + "\n")
    t0 = time.time(); print(len(J), "lines to run", flush=True)
    with ThreadPoolExecutor(a.parallel) as ex:
        F = {ex.submit(loop.line, b, m, r, small, big, a.seed, a.budget, log, past.get(f"{b}|{m}|{r}", [])): (b, m, r) for b, m, r in J}
        for i, f in enumerate(as_completed(F)):
            try: d = f.result()
            except BaseException as e: print("FAILED", F[f], repr(e)[:200], flush=True); continue
            with open(out, "a") as h: h.write(json.dumps(d) + "\n")
            print(f"{i + 1}/{len(J)} {(time.time() - t0) / 60:.1f}m", d["brain"].split("/")[-1], d["arm"], d["rep"], d["start"], "->", d["end"], "alive" if d["alive"] else "DEAD", [b["fate"] for b in d["births"]], "small", small.calls, "hits", small.hits, flush=True)
    if k: k.on = False
