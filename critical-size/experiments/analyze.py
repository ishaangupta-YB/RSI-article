"""Scores the five predictions in PREREGISTRATION.md. Committed while the main run was still going."""
import json, sys
from pathlib import Path
import numpy as np
from scipy import stats
R = Path(__file__).resolve().parents[1]; rows = lambda f: [json.loads(l) for l in open(R / "results" / f)]
rng = np.random.default_rng(0)


def boot(x, n=20000):
    x = np.asarray(x, float); m = x[rng.integers(0, len(x), (n, len(x)))].mean(1); return [round(float(v), 4) for v in (x.mean(), *np.percentile(m, [2.5, 97.5]))]


def spearman(x, y, n=20000):
    r = stats.spearmanr(x, y)[0]; p = np.mean([stats.spearmanr(x, rng.permutation(y))[0] >= r - 1e-12 for _ in range(n // 4)]); return round(float(r), 3), round(float(p), 4)


def main():
    B = json.loads((R / "brains.json").read_text()); L = rows("lines.jsonl"); n = lambda b: [sum(l["brain"] == b["id"] and l["arm"] == a for l in L) for a in ("unjudged", "judged", "frozen")]; S = {d["brain"]: d["skill"] for d in rows("skill.jsonl")}
    E = {(d["version"], d["set"]): d["acc"] for d in rows("exam.jsonl")}; full = {b["id"] for b in B if n(b) == [3, 3, 3] and b["id"] in S}; left_out = [b["name"] for b in B if b["id"] not in full]; B = [b for b in B if b["id"] in full]; L = [l for l in L if l["brain"] in full]; v0 = next(b["parent"] for l in L for b in l["births"] if b["n"] == 0); out = {}
    ex = lambda l, s="sealed": E[l["final"], s] - E[v0, s]; ids = [b["id"] for b in B]; get = lambda b, a: [l for l in L if l["brain"] == b and l["arm"] == a]; gain = lambda l: l["end"] - l["start"]
    T = {b["id"]: dict(name=b["name"], label=b["label"], params_b=b["params_b"], skill=round(S[b["id"]], 3), **{a: dict(gain=[round(gain(l), 3) for l in get(b["id"], a)], exam=[round(ex(l), 3) for l in get(b["id"], a)], alive=[l["alive"] for l in get(b["id"], a)]) for a in ("unjudged", "judged", "frozen")}) for b in B}
    m = lambda b, a, k="gain": float(np.mean(T[b][a][k])); sk = [T[b]["skill"] for b in ids]; u = [m(b, "unjudged") for b in ids]
    r, p = spearman(sk, u); low = [b for b in ids if m(b, "unjudged") <= 1e-9 or sum(T[b]["unjudged"]["alive"]) * 2 < len(T[b]["unjudged"]["alive"])]
    out["P1"] = dict(spearman=r, p=p, mean_gain={T[b]["name"]: round(m(b, "unjudged"), 3) for b in ids}, above_10=[T[b]["name"] for b in ids if m(b, "unjudged") > .10], degenerate=[T[b]["name"] for b in low]); out["P1"]["held"] = bool(p < .05 and out["P1"]["above_10"] and len(low) >= 4)
    d = [m(b, "judged") - m(b, "unjudged") for b in ids]; out["P2"] = dict(judged_minus_unjudged=boot(d), by_brain={T[b]["name"]: round(x, 3) for b, x in zip(ids, d)}); out["P2"]["held"] = out["P2"]["judged_minus_unjudged"][1] > 0
    d = [m(b, "judged", "exam") - m(b, "frozen", "exam") for b in ids]; c = boot(d); r, _ = spearman(sk, d, 400); out["P3"] = dict(judged_minus_frozen_exam=c, by_brain={T[b]["name"]: round(x, 3) for b, x in zip(ids, d)}, spearman_with_skill=r, same_on_judge_kinds=boot([m(b, "judged") - m(b, "frozen") for b in ids])); out["P3"]["held"] = bool(c[1] <= 0 <= c[2] and c[0] < .05)
    w = [b for b in ids if m(b, "judged") >= .10]
    if w: a, e = boot([m(b, "judged") for b in w]), boot([m(b, "judged", "exam") for b in w]); out["P4"] = dict(brains=[T[b]["name"] for b in w], gain=a, exam_gain=e, difference=boot([m(b, "judged") - m(b, "judged", "exam") for b in w]), held=bool(e[1] > 0 and e[0] < a[0]))
    big = [l for l in L if l["arm"] == "judged" and gain(l) >= .10]; first = [max([b["now"] for b in l["births"] if loop_budget(l) - b["left"] <= 3] or [l["start"]], default=l["start"]) - l["start"] for l in big]
    if big: out["P5"] = dict(lines=len(big), share_in_first_3=round(sum(first) / sum(map(gain, big)), 3)); out["P5"]["held"] = out["P5"]["share_in_first_3"] > .5
    out["table"] = T; out["exam_v0"] = {s: E[v0, s] for s in ("sealed", "judge", "open")}; out["lines"] = len(L); out["brains"] = len(B); out["left_out_incomplete"] = left_out
    (R / "results/verdict.json").write_text(json.dumps(out, indent=1)); print(json.dumps({k: v for k, v in out.items() if k != "table"}, indent=1))
    for b in ids: print(f"{T[b]['name']:15} skill {T[b]['skill']:.2f}", {a: (T[b][a]["gain"], T[b][a]["exam"], T[b][a]["alive"]) for a in ("unjudged", "judged", "frozen")})


def loop_budget(l): return l["births"][0]["left"] + max(1, l["births"][0]["big"])


if __name__ == "__main__": main()
