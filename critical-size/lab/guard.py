"""Watches the bill. Adds up server hours of this project, drops the follow-up brains first when money gets tight, then all hosted brains, and stops every server when the work is done, stuck or over the limit."""
import json, os, sys, time
from datetime import datetime, timezone
from pathlib import Path
from e2b import Sandbox, SandboxQuery
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R)); from lab import fleet
STATE = Path("/tmp/critical-size-hours.json"); SOFT, HARD, END, STUCK = 45, 58, 65, 2 * 3600; key = os.environ["SANDBOX_KEY"]
MORE = {b["id"] for b in json.loads((R / "brains_more.json").read_text())}
rows = lambda: sum(sum(1 for _ in open(f)) for f in [*R.glob("results/*.trace.jsonl"), R / "results/skill.jsonl", *R.glob("results/improver.jsonl")])
hours = json.loads(STATE.read_text())["hours"] if STATE.exists() else float(sys.argv[1]); last, seen, moved = time.time(), rows(), time.time(); said = ""


def say(s):
    global said
    if s != said: print(time.strftime("%H:%M:%S", time.gmtime()), f"{hours:.1f} h", s, flush=True); said = s


while True:
    time.sleep(30)
    try:
        q, n = Sandbox.list(api_key=key, query=SandboxQuery(metadata={"job": fleet.NAME}), limit=100), 0
        while q.has_next: n += len(q.next_items())
        now = time.time(); hours += n * (now - last) / 3600; last = now; STATE.write_text(json.dumps(dict(hours=round(hours, 2), servers=n)))
        r = rows(); moved = now if r != seen else moved; seen = r; W = fleet.WANT.read_text().split() if fleet.WANT.exists() else []
        keep = [b for b in W if hours < SOFT or (b not in MORE and hours < HARD)]
        if keep != W: fleet.WANT.write_text("".join(b + "\n" for b in keep)); say(f"dropped {set(W) - set(keep)}")
        why = "done" if Path("/tmp/all.done").exists() and Path("/tmp/hosted.done").exists() else "limit" if hours > END else "no new row for two hours" if now - moved > STUCK else ""
        if why: fleet.POOL.with_suffix(".n").write_text("0"); fleet.WANT.write_text(""); say(f"stopping, {why}, stopped {fleet.stop()}"); Path("/tmp/guard.stopped").write_text(why)
    except Exception as e: say(repr(e)[:150])
