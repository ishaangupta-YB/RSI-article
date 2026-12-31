"""Scores versions a second time and compares. Used on 31 December 2026 to see whether the worker outage around 08:00 UTC had harmed any score. Arguments: lines file, cache, first time of day."""
import json, sys, warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
warnings.filterwarnings("ignore")
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from lab import fleet, jail, loop, models, tasks
name, cache, since, seed = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
T = [d for d in map(json.loads, open(R / f"results/{name}.trace.jsonl")) if d.get("score") is not None and (d["time"] >= since or d["sec"][2] >= 890)]
small = models.Small(cache=R / cache); k = fleet.Follow(small); tasks.make("judge", 1, 1)


def one(d):
    r = jail.solve((R / f"results/versions/{d['child']}.py").read_text(encoding="utf-8"), tasks.make("judge", 10_000 + seed + int(d["line"].split("|")[2]), loop.JUDGE_PER), small)
    return d, sum(x["correct"] for x in r) / len(r), sum(x["error"] is not None for x in r)


bad = 0
with ThreadPoolExecutor(8) as ex:
    for d, s, c in ex.map(one, T):
        if abs(s - d["score"]) > 1e-3 or c != d["crashed"]: bad += 1; print(d["time"], d["line"], d["n"], "score", d["score"], "->", round(s, 4), "crashed", d["crashed"], "->", c, flush=True)
print(len(T), "births scored again,", bad, "differ; new worker calls", small.calls, "cached", small.hits); k.on = False
