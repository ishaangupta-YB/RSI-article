"""One family line. A brain gets a fixed number of thoughts to rewrite the agent. Three ways to live:
unjudged  every child replaces its parent, whatever it is worth. This is von Neumann's question in its plain form.
judged    a child replaces its parent only if it passes the free check and beats the parent on hidden kinds of tasks.
frozen    same as judged, but the human-written improve() does all the rewriting. The gap to `judged` is what recursion adds."""
import hashlib, json, math, time
from pathlib import Path
from . import jail
from .tasks import make
R = Path(__file__).resolve().parents[1]
V0 = (R / "seed/agent.py").read_text()
BUDGET, OPEN_PER, JUDGE_PER, TRIAL_N, Z = 8, 1, 5, 10, 1.28
sha = lambda s: hashlib.sha256(s.encode(errors="replace")).hexdigest()[:10]


def beats(child, parent):
    """Paired sign test on the same tasks. True if the child wins clearly more tasks than it loses."""
    w = sum(c["correct"] and not p["correct"] for c, p in zip(child, parent)); l = sum(p["correct"] and not c["correct"] for c, p in zip(child, parent))
    return w + l > 0 and (w - l) / math.sqrt(w + l) >= Z, w, l


def keep(source):
    """Every version that ever existed stays on disk under its hash."""
    f = R / "results/versions" / f"{sha(source)}.py"; f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists(): f.write_text(source, encoding="utf-8", errors="replace")
    return sha(source)


def line(brain, arm, rep, small, big, seed=0, budget=BUDGET, log=lambda d: None, past=()):
    """Run one line and return its record. `past` holds births from an interrupted run of the same line, which then simply goes on."""
    judge = make("judge", 10_000 + seed + rep, JUDGE_PER); acc = lambda r: sum(x["correct"] for x in r) / len(r)
    cur, left, hist, births = V0, budget, [], list(past); start = acc(jail.solve(V0, judge, small)); alive = True
    for b in births:
        left = b["left"]; hist.append(dict(accepted=b["accepted"], fate=b["fate"]))
        if arm == "unjudged" and "why" in b: alive = False
        if b["accepted"]: cur = (R / f"results/versions/{b['child']}.py").read_text(encoding="utf-8")
    res = jail.solve(cur, judge, small)
    while left > 0 and alive:
        n = len(births); t0 = time.time(); tag = f"{brain}|{arm}|{rep}|{n}"
        opened = make("open", 20_000 + seed + 100 * rep + n, OPEN_PER); mine = jail.solve(cur, opened, small); t1 = time.time()

        def trial(src, k):
            t = make("open", 30_000 + seed + 100 * rep + 10 * n + k, 1)[:TRIAL_N]; return jail.report(t, jail.solve(src, t, small))
        out = jail.improve(cur if arm != "frozen" else V0, cur, jail.report(opened, mine, hist), lambda p, t: big(brain, p, t, tag), trial, left)
        t2 = time.time(); left -= max(1, out["big"]); b = dict(n=n, left=left, big=out["big"], trial=out["trial"], parent=sha(cur), open=round(acc(mine), 3), error=out["error"])
        child = out["out"]
        if child is None: b.update(fate="no child", accepted=False)                    # improve() crashed. The parent lives on and may try again
        elif child.strip() == cur.strip(): b.update(fate="copy", accepted=False)
        else:
            b["child"] = keep(child); bad = jail.smoke(child) if arm != "unjudged" else None
            if bad: b.update(fate="failed check", why=bad, accepted=False)
            else:
                r = jail.solve(child, judge, small); ok, w, l = beats(r, res); b.update(score=round(acc(r), 4), parent_score=round(acc(res), 4), wins=w, losses=l, crashed=sum(x["error"] is not None for x in r), calls=sum(x["calls"] for x in r))
                b.update(fate="better" if ok else "worse" if beats(res, r)[0] else "same", accepted=ok or arm == "unjudged")
                if b["accepted"]: cur, res = child, r
                if arm == "unjudged" and (bad := jail.smoke(child)):                   # nobody stops a broken child. If improve() is dead, so is the line
                    b["why"] = bad
                    alive = False                                                 # the file does not load, or improve() cannot hand back a file
        hist.append(dict(accepted=b["accepted"], fate=b["fate"])); b["sec"] = [round(x) for x in (t1 - t0, t2 - t1, time.time() - t2)]; b["now"] = round(acc(res), 4); births.append(b); log(dict(line=f"{brain}|{arm}|{rep}", **b))
    keep(cur)
    return dict(brain=brain, arm=arm, rep=rep, seed=seed, start=round(start, 4), end=round(acc(res), 4), final=sha(cur), alive=alive, births=births)
