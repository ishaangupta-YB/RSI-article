"""Every number the article quotes about this experiment, computed from the result files."""
import json
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parents[1]; rows = lambda f: [json.loads(l) for l in open(R / "results" / f)] if (R / "results" / f).exists() else []
ABOVE = "gemma-26b qwen3.8-27b gemma4-31b qwen3.5-35b glm-flash mimo-flash deepseek-flash".split()


def main():
    B = {b["id"]: b for f in ("brains.json", "brains_more.json") for b in json.loads((R / f).read_text())}; L = rows("lines.jsonl") + rows("lines_more.jsonl"); T = rows("lines.trace.jsonl") + rows("lines_more.trace.jsonl"); E = {(d["version"], d["set"]): d for d in rows("exam.jsonl")}; S = {d["name"]: d["skill"] for d in rows("skill.jsonl")}
    T = [d for d in T if d["line"].split("|")[0] in B]; n = lambda l: B[l["brain"]]["name"]; pc = lambda x: round(100 * float(x), 1); v0 = next(b["parent"] for l in L for b in l["births"] if b["n"] == 0); up = lambda l: n(l) in ABOVE; o = {}
    o["births"] = len(T); o["lines_finished"] = len(L); o["brains_with_finished_lines"] = len({l["brain"] for l in L}); o["brains_with_births"] = len({d["line"].split("|")[0] for d in T}); o["versions"] = len({d["child"] for d in T if d.get("child")})
    for w, k in ((False, "below"), (True, "above")):
        for a in ("unjudged", "judged", "frozen"):
            X = [l for l in L if up(l) == w and l["arm"] == a]
            if X: g = [l["end"] - l["start"] for l in X]; o[f"{k}_{a}"] = dict(lines=len(X), brains=len({l["brain"] for l in X}), dead=sum(not l["alive"] for l in X), mean_gain=pc(np.mean(g)), min=pc(min(g)), max=pc(max(g)), gained_10=sum(x >= .1 for x in g), lost=sum(x < 0 for x in g), start=pc(np.mean([l["start"] for l in X])), end=pc(np.mean([l["end"] for l in X])))
    o["by_brain"] = {}
    for b in B.values():
        X = [l for l in L if l["brain"] == b["id"]]
        if X: o["by_brain"][b["name"]] = dict(skill=pc(S[b["name"]]) if b["name"] in S else None, **{a: dict(gain=[pc(l["end"] - l["start"]) for l in X if l["arm"] == a], mean=pc(np.mean([l["end"] - l["start"] for l in X if l["arm"] == a])), dead=sum(not l["alive"] for l in X if l["arm"] == a), exam=[pc(E[l["final"], "sealed"]["acc"]) for l in X if l["arm"] == a and (l["final"], "sealed") in E]) for a in ("unjudged", "judged", "frozen") if any(l["arm"] == a for l in X)})
    J = [l for l in L if up(l) and l["arm"] in ("judged", "frozen") and (l["final"], "sealed") in E and (l["final"], "judge") in E]; ref = json.loads((R / "article/refs.json").read_text())["coder"]
    if J: o["exam"] = dict(seed={s: pc(E[v0, s]["acc"]) for s in ("sealed", "judge")}, by_hand={s: pc(E[ref, s]["acc"]) for s in ("sealed", "judge")}, above_judged_mean={s: pc(np.mean([E[l["final"], s]["acc"] for l in J if l["arm"] == "judged"])) for s in ("sealed", "judge")}, best_sealed=max((pc(E[l["final"], "sealed"]["acc"]), n(l), l["arm"], l["rep"], l["final"]) for l in L if (l["final"], "sealed") in E), families={f: pc(np.mean([E[l["final"], "sealed"]["family"][f] / 12 for l in J])) for f in E[v0, "sealed"]["family"]})
    P = [l for l in L if up(l) and l["arm"] == "judged" and l["end"] - l["start"] >= .1]; first = [max([b["now"] for b in l["births"] if 8 - b["left"] <= 3] or [l["start"]]) - l["start"] for l in P]
    if P: o["share_of_gain_in_first_3_calls"] = round(sum(first) / sum(l["end"] - l["start"] for l in P), 3); o["share_in_first_call"] = round(sum(l["births"][0]["now"] - l["start"] for l in P) / sum(l["end"] - l["start"] for l in P), 3)
    o["births_with_a_trial"] = sum(d["trial"] > 0 for d in T); o["brains_that_used_trials"] = sorted({B[d["line"].split("|")[0]]["name"] for d in T if d["trial"] > 0}); o["ideas"] = json.loads((R / "results/ideas.json").read_text())["total"]
    o["own_share_of_calls"] = {k: v for k, v in sorted({f: sum(1 for d in rows(f) if not d.get("error")) for f in ("lines.ledger.jsonl", "lines_more.ledger.jsonl", "skill.ledger.jsonl", "lines_long.ledger.jsonl", "lines_recursion.ledger.jsonl", "improver.ledger.jsonl")}.items())}
    (R / "results/facts.json").write_text(json.dumps(o, indent=1)); print(json.dumps(o, indent=1))


if __name__ == "__main__": main()
