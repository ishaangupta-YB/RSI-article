"""The full loop, no human in it. Language models rewrite the champion's source, the champion tunes the rewrites and itself,
a statistical gate on fresh tasks decides, and a promoted program becomes the next tuner.
For measurement only, every rewrite is ALSO tuned by the original v0 program. That copy never influences the loop."""
import json, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R0 = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R0))
from tabletop.agent import invent
from tabletop.inventor import quota
from tabletop.prompts import INVENT, DIRECTIONS
from tabletop.opt_v0 import SOURCE
OUT = R0 / "results/evolve"; OUT.mkdir(parents=True, exist_ok=True)
FAM = ["ellipsoid", "rosenbrock", "rastrigin", "sharp", "ackley"]
V0 = dict(src=SOURCE, u=None)


def sub(**j):
    try:
        o = subprocess.run([sys.executable, "-m", "tabletop.tune"], input=json.dumps(j), cwd=R0, capture_output=True, text=True, timeout=900)
        return json.loads(o.stdout.splitlines()[-1]) if o.returncode == 0 else dict(error=o.stderr[-300:])
    except Exception as e:
        return dict(error=repr(e)[:200])


def log(**d):
    d["time"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open(OUT / "trace.jsonl", "a") as f: f.write(json.dumps(d) + "\n")
    print({k: (v if len(str(v)) < 160 else str(v)[:160]) for k, v in d.items() if k not in ("src", "u")}, flush=True)


def contest(rnd, champ, keys):
    """Tune every candidate twice (champion as tuner, v0 as tuner), then let the gate decide."""
    def one(k):
        src = (R0 / f"results/inventions/{k}.py").read_text()
        t = [sub(fn="tune", tuner=dict(src=x["src"], u=x["u"], follow=False), target=dict(src=src, u=None), gens=3, seed=rnd * 100) for x in (champ, V0)]
        if any("error" in x for x in t): return dict(key=k, error=[x.get("error") for x in t])
        d = sub(fn="duel", a=dict(src=src, u=t[0]["u"]), b=dict(src=champ["src"], u=champ["u"]), seed=rnd * 100)
        return dict(key=k, src=src, u=t[0]["u"], p_raw=t[0]["p"][0], p_by_champion=t[0]["p"][-1], p_by_v0=t[1]["p"][-1], trace=t[0]["p"], **d)
    with ThreadPoolExecutor(2) as ex: res = list(ex.map(one, keys))
    for r in res: log(event="candidate", round=rnd, **{k: v for k, v in r.items() if k != "src"})
    good = sorted((r for r in res if "error" not in r), key=lambda r: -r["pa"])
    if good and good[0]["pa"] > good[0]["pb"]:       # winner of the first duel must win again on tasks nobody was selected on
        g = good[0]; d = sub(fn="duel", a=dict(src=g["src"], u=g["u"]), b=dict(src=champ["src"], u=champ["u"]), seed=rnd * 100 + 50)
        ok = d.get("t", 0) > 2.33
        log(event="gate", round=rnd, key=g["key"], promoted=ok, **d)
        if ok: return dict(src=g["src"], u=g["u"], key=g["key"]), good
    return champ, good


def selftune(rnd, champ, gens=6):
    r = sub(fn="tune", tuner=dict(src=champ["src"], u=champ["u"]), target=dict(src=champ["src"], u=champ["u"]), gens=gens, seed=rnd * 100 + 77)
    log(event="selftune", round=rnd, key=champ["key"], **r)
    return dict(champ, u=r["u"]) if "u" in r else champ


if __name__ == "__main__":
    rounds, agents = int(sys.argv[1]), int(sys.argv[2])
    st = OUT / "state.json"
    if st.exists():
        s = json.loads(st.read_text())
    else:
        champ = selftune(0, dict(src=SOURCE, u=[0.0] * 56, key="v0"), 10)
        first = [json.loads(l)["key"] for l in open(R0 / "results/inventions/foreign_set.jsonl")]
        champ, good = contest(1, champ, first)       # round 1 uses the programs written from v0 on 25 December
        champ = selftune(1, champ)
        s = dict(round=1, champ=champ, tried=[(g["key"], round(g["pa"], 2)) for g in good], second=next((g["src"] for g in good if g["key"] != champ["key"]), None))
        st.write_text(json.dumps(s))
    for rnd in range(s["round"] + 1, s["round"] + 1 + rounds):
        champ = s["champ"]
        d = sub(fn="duel", a=dict(src=champ["src"], u=champ["u"]), b=dict(src=champ["src"], u=None), seed=rnd * 100 + 60)
        extra = ("Score by family after tuning (lower is better): " + ", ".join(f"{n} {-v:.2f}" for n, v in zip(FAM, d["by_family"][0]))
                 + ".\nEarlier rewrites and their final scores: " + ", ".join(f"{k} {-p:.2f}" for k, p in s["tried"][-12:]) + ".\n")
        dirs = ["find the weakest family above and fix the reason for it without hurting the others, with a small targeted change",
                "keep the algorithm and expose better constants: choose D up to 40, give every learning rate, weight and threshold its own u[i]",
                "make the first 100 evaluations much faster without losing late convergence"] + DIRECTIONS[1:]
        def job(i):
            e = extra
            if i == 1 and s.get("second"): e += "Another good program, borrow what helps:\n```python\n" + s["second"] + "\n```\n"
            return invent(INVENT.format(score=-d["pb"], tuned=-d["pa"], source=champ["src"].strip(), extra=e, direction=dirs[i % len(dirs)]), f"r{rnd}a{i}", first=(4, 2, 4, 2, 4, 3)[i % 6], repairs=1)
        with ThreadPoolExecutor(agents) as ex: trails = list(ex.map(job, range(agents)))
        keys = [t[-1]["key"] for t in trails if t and t[-1]["ok"]]
        log(event="invented", round=rnd, working=keys, failed=[t[-1]["why"][:120] if t else "no reply" for t in trails if not t or not t[-1]["ok"]], quota=quota())
        champ, good = contest(rnd, champ, keys)
        champ = selftune(rnd, champ)
        s = dict(round=rnd, champ=champ, tried=s["tried"] + [(g["key"], round(g["pa"], 2)) for g in good],
                 second=next((g["src"] for g in good if g["key"] != champ["key"]), s.get("second")))
        st.write_text(json.dumps(s))
        if quota()[0] < agents: print("quota nearly spent, stopping"); break
