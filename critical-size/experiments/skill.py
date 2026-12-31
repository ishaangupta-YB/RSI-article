"""How good is each brain by itself? The fixed agent in seed/coder.py runs with the brain in the place of the small worker."""
import json, sys, warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
warnings.filterwarnings("ignore")
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from lab import jail, models, tasks
if __name__ == "__main__":
    jail.WALL = 7000                                                 # the brain may have to queue at the provider, which is not its fault
    out = R / "results/skill.jsonl"; have = {json.loads(l)["brain"] for l in open(out)} if out.exists() else set(); src = (R / "seed/coder.py").read_text()
    T = [t for s in tasks.splits() for t in tasks.make(s, 50_000, 1)]; big = models.Big(ledger=R / "results/skill.ledger.jsonl", local="http://127.0.0.1:8099")

    only = sys.argv[1:]

    def one(b):
        if b["id"] in have or (only and b["name"] not in only): return
        from lab import fleet
        if b["id"].startswith("local:"): small = models.Small(); fleet.Follow(small); r = jail.solve(src, T, small)      # the worker as its own brain runs on the worker servers
        else: r = jail.solve(src, T, lambda p, sy, t, m, nth: big(b["id"], p, 0.0, "skill", max_tokens=8000))
        d = dict(brain=b["id"], name=b["name"], n=len(T), skill=sum(x["correct"] for x in r) / len(T), solved=[t["family"] for t, x in zip(T, r) if x["correct"]], errors=sum(x["error"] is not None for x in r))
        with open(out, "a") as f: f.write(json.dumps(d) + "\n")
        print(d["name"], round(d["skill"], 3), "errors", d["errors"], flush=True)
    with ThreadPoolExecutor(4) as ex: list(ex.map(one, [b for f in ("brains.json", "brains_more.json") for b in json.loads((R / f).read_text())]))
