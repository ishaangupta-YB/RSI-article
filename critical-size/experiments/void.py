"""Takes back births that the clock killed while improve() was still waiting for a brain. Until 31 December 2026, 08:23 UTC, improve() had a wall limit of 3000 seconds, and queueing at the provider or a
dead server of ours counted against it. The rule looks only at the clock: such a birth and every later birth of its line are moved to results/pilot, and the line goes on from the birth before."""
import json
from pathlib import Path
R = Path(__file__).resolve().parents[1] / "results"; LIMIT = 3000
rows = lambda f: [json.loads(l) for l in open(f)]
dump = lambda f, L, m="w": open(f, m).writelines(json.dumps(d) + "\n" for d in L)
for name in ("lines", "lines_more", "lines_long", "lines_recursion"):
    t, o = R / f"{name}.trace.jsonl", R / f"{name}.jsonl"; T = rows(t); L = rows(o) if o.exists() else []; first = {}
    for d in T:
        if d["sec"][1] >= LIMIT and "killed" in str(d["error"]): first[d["line"]] = min(d["n"], first.get(d["line"], 99))
    gone = [d for d in T if d["n"] >= first.get(d["line"], 99)]; key = lambda l: f"{l['brain']}|{l['arm']}|{l['rep']}"
    if not gone: continue
    dump(R / "pilot/waited.trace.jsonl", [dict(file=name, **d) for d in gone], "a"); dump(R / "pilot/waited.lines.jsonl", [l for l in L if key(l) in first], "a")
    dump(t, [d for d in T if d["n"] < first.get(d["line"], 99)]); dump(o, [l for l in L if key(l) not in first])
    print(name, "lines", len(first), "births taken back", len(gone), "of them killed", sum("killed" in str(d["error"]) for d in gone), first)
