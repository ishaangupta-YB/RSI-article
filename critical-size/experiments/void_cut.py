"""Takes back births that a silent five-minute cut may have shaped. The way to our own servers drops a connection that sends nothing for 300 seconds, and until 31 December 2026, 10:55 UTC, own() waited in
silence. A long reply was lost and drawn again, so only short replies came back. The rule looks only at the clock: a birth whose brain call needed more than one try and whose improve() ran at least 300 seconds
longer than the try that worked, and every later birth of its line, are moved to results/pilot. The line goes on from the birth before."""
import collections, json
from pathlib import Path
R = Path(__file__).resolve().parents[1] / "results"
rows = lambda f: [json.loads(l) for l in open(f)]
dump = lambda f, L, m="w": open(f, m).writelines(json.dumps(d) + "\n" for d in L)
for name in ("lines", "lines_more"):
    t, o = R / f"{name}.trace.jsonl", R / f"{name}.jsonl"; T, L, by, first = rows(t), rows(o), collections.defaultdict(list), {}
    for d in rows(R / f"{name}.ledger.jsonl"):
        if d.get("own") and not d.get("stream") and "sec" in d and d["tries"] > 1: by[d["tag"]].append(d["sec"])
    for d in T:
        if any(d["sec"][1] - s >= 300 for s in by[f"{d['line']}|{d['n']}"]): first[d["line"]] = min(d["n"], first.get(d["line"], 99))
    gone = [d for d in T if d["n"] >= first.get(d["line"], 99)]; key = lambda l: f"{l['brain']}|{l['arm']}|{l['rep']}"
    if not gone: continue
    dump(R / "pilot/cut.trace.jsonl", [dict(file=name, **d) for d in gone], "a"); dump(R / "pilot/cut.lines.jsonl", [l for l in L if key(l) in first], "a")
    dump(t, [d for d in T if d["n"] < first.get(d["line"], 99)]); dump(o, [l for l in L if key(l) not in first])
    print(name, "lines", len(first), "births taken back", len(gone), dict(collections.Counter(d["line"].split("|")[0] for d in gone)), "finished lines among them", sum(key(l) in first for l in L), "accepted births among them", sum(d["accepted"] for d in gone if "|unjudged" not in d["line"]))
