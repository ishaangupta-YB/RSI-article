"""Finishes lines whose brain was asleep at the provider. Looks at the public catalogue and runs sweep.py only for brains that are awake."""
import json, subprocess, sys, time, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[1]
JOBS = [("brains.json", "unjudged,judged,frozen", "results/lines.jsonl", "results/small_cache.sqlite"), ("brains_more.json", "unjudged,judged", "results/lines_more.jsonl", "results/small_cache_more.sqlite")]


def awake():
    q = urllib.request.Request("https://api.hub.sybil.com/hub/catalog", headers={"User-Agent": "python-client"}); return {x["id"] for x in json.load(urllib.request.urlopen(q, timeout=30)) if x.get("serving") == "live"}


end = time.time() + 60 * float(sys.argv[1]); sys.path.insert(0, str(R))
from lab import fleet
while time.time() < end:
    try: up = awake() | set(fleet.OWN) | {"local:qwen2.5-coder-0.5b"}
    except Exception as e: print("catalogue:", repr(e)[:80], flush=True); time.sleep(30); continue
    left = 0
    for lst, arms, out, cache in JOBS:
        have = [(d["brain"], d["arm"], d["rep"]) for d in map(json.loads, open(R / out))] if (R / out).exists() else []; miss = [b for b in json.loads((R / lst).read_text()) if sum(h[0] == b["id"] for h in have) < 3 * len(arms.split(","))]; left += len(miss); go = [b["name"] for b in miss if b["id"] in up]
        if go:
            print(time.strftime("%H:%M:%S", time.gmtime()), "awake and unfinished:", go, "asleep:", [b["name"] for b in miss if b["id"] not in up], flush=True)
            subprocess.run([sys.executable, "-W", "ignore", "-u", "experiments/sweep.py", "--list", lst, "--arms", arms, "--brains", ",".join(go), "--reps", "3", "--seed", "100", "--parallel", "60", "--rpm", sys.argv[2], "--places", "4", "--cache", cache, "--out", out], cwd=R)
    if not left: print("all lines finished", flush=True); break
    time.sleep(20)
