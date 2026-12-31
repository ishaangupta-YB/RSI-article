"""Follow-up C. The same parents, rewritten by the seed's improve() and by evolved ones, with the same brain."""
import json, statistics, sys, warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
warnings.filterwarnings("ignore")
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from lab import fleet, jail, loop, models, tasks
BRAINS = ["deepseek-ai/DeepSeek-V4.1-Flash-1214", "zai-org/GLM-5.3-Flash", "google/gemma-4-26B-A4B-it"]; TRIES = 4
src = lambda v: (R / f"results/versions/{v}.py").read_text(encoding="utf-8")


def setup():
    L = [json.loads(l) for l in open(R / "results/lines.jsonl")]; J = [l for l in L if l["arm"] == "judged" and l["brain"] in BRAINS]; v0 = loop.sha(loop.V0)
    first = sorted((b["score"], b["child"]) for l in J for b in [next((b for b in l["births"] if b["accepted"]), None)] if b)
    mid = first[(len(first) - 1) // 2][1]; return v0, mid, [(l["brain"], l["final"], l["rep"]) for l in J if l["final"] != v0]


if __name__ == "__main__":
    out = R / "results/improver.jsonl"; done = {(d["brain"], d["driver"], d["parent"], d["k"]) for d in map(json.loads, open(out))} if out.exists() else set()
    v0, mid, E = setup(); small = models.Small(); keep = fleet.Follow(small); big = models.Big(ledger=R / "results/improver.ledger.jsonl"); judge = tasks.make("judge", 61_000, loop.JUDGE_PER)
    # the seed's improve() runs as often as all evolved ones of the same brain together
    J = [(b, d, p, k) for p in (v0, mid) for b in BRAINS for d, ks in [(v0, range(TRIES * sum(e[0] == b for e in E)))] + [(e[1], range(TRIES)) for e in E if e[0] == b] for k in ks]
    J = [j for j in J if j not in done]
    if not J: print("all tries done"); (R / "results/improver.done").touch(); raise SystemExit
    print("mid parent", mid, len(J), "tries", flush=True); acc = lambda r: sum(x["correct"] for x in r) / len(r)
    base = {p: acc(jail.solve(src(p), judge, small)) for p in (v0, mid)}

    def one(j):
        b, d, p, k = j; T = tasks.make("open", 60_000 + k, loop.OPEN_PER); rep = jail.report(T, jail.solve(src(p), T, small))

        def trial(s, n): t = tasks.make("open", 62_000 + 10 * k + n, 1)[:loop.TRIAL_N]; return jail.report(t, jail.solve(s, t, small))
        o = jail.improve(src(d), src(p), rep, lambda q, t: big(b, q, t, f"improver|{d}|{p}|{k}"), trial, 3); c = o["out"]
        s = base[p] if c is None or c.strip() == src(p).strip() else acc(jail.solve(c, judge, small))
        if c is not None: loop.keep(c)
        return dict(brain=b, driver=d, evolved=d != v0, parent=p, mid=p == mid, k=k, base=round(base[p], 4), score=round(s, 4), child=loop.sha(c) if c is not None else None, big=o["big"], trial=o["trial"], error=o["error"])
    with ThreadPoolExecutor(16) as ex:
        for f in as_completed([ex.submit(one, j) for j in J]):
            try: r = f.result()
            except BaseException as e: print("FAILED", repr(e)[:200], flush=True); continue
            with open(out, "a") as f: f.write(json.dumps(r) + "\n")
            print(r["brain"].split("/")[-1], "evolved" if r["evolved"] else "seed", "mid" if r["mid"] else "v0", r["base"], "->", r["score"], "calls", r["big"], "trials", r["trial"], r["error"] or "", flush=True)
    keep.on = False
