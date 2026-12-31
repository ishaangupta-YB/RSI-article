"""Scores the three follow-ups in PREREGISTRATION_2.md. Written before their data were complete."""
import json
from pathlib import Path
import numpy as np
from scipy import stats
R = Path(__file__).resolve().parents[1]; rng = np.random.default_rng(0)
rows = lambda f: [json.loads(l) for l in open(R / "results" / f)] if (R / "results" / f).exists() else []
BIG = ["deepseek-ai/DeepSeek-V4.1-Flash-1214", "zai-org/GLM-5.3-Flash", "google/gemma-4-26B-A4B-it"]
r3 = lambda x: [round(float(v), 4) for v in x]


def size_or_skill():
    B = [b for f in ("brains.json", "brains_more.json") for b in json.loads((R / f).read_text())]; L = rows("lines.jsonl") + rows("lines_more.jsonl"); S = {d["brain"]: d["skill"] for d in rows("skill.jsonl")}
    g = lambda b, a: [l["end"] - l["start"] for l in L if l["brain"] == b["id"] and l["arm"] == a]; T = [(b, S[b["id"]], np.mean(g(b, "judged")), np.mean(g(b, "unjudged"))) for b in B if b["id"] in S and g(b, "judged")]
    P = [t for t in T if t[0]["params_b"]]; sk, pa, ga = np.array([t[1] for t in P]), np.array([t[0]["params_b"] for t in P]), np.array([t[2] for t in P]); f = lambda i: (stats.spearmanr(sk[i], ga[i])[0], stats.spearmanr(pa[i], ga[i])[0])
    a, b = f(np.arange(len(P))); D = [x - y for x, y in (f(rng.integers(0, len(P), len(P))) for _ in range(4000)) if np.isfinite(x) and np.isfinite(y)]
    out = dict(brains=len(P), skill=round(float(a), 3), size=round(float(b), 3), difference=r3([a - b, *np.percentile(D, [2.5, 97.5])]), held=bool(a > b))
    # exploratory: where is the line? A brain counts as above it when its judged lines gain 10 points or more on average
    out["above"] = {t[0]["name"]: [round(t[1], 3), t[0]["params_b"], round(float(t[2]), 3), round(float(t[3]), 3)] for t in sorted(T, key=lambda t: t[1])}; return out


def explosive():
    L = rows("lines_long.jsonl")
    if not L: return None
    out = {}
    for arm in ("judged", "unjudged"):
        E, Z = [], []
        for l in L:
            if l["arm"] != arm: continue
            y, used = {0: l["start"]}, 0
            for b in l["births"]: used += max(1, b["big"]); y[used] = b["now"]
            at = lambda n: y[max(k for k in y if k <= n)]; E.append((at(8) - at(0)) / 8); Z.append((l["end"] - at(8)) / 16)
        out[arm] = dict(lines=len(E), per_call_1_to_8=round(100 * float(np.mean(E)), 2), per_call_9_to_24=round(100 * float(np.mean(Z)), 2), late=r3(100 * np.array(Z)), early=r3(100 * np.array(E)))
    e, z = (np.mean([out[a][k] for a in out]) for k in ("per_call_1_to_8", "per_call_9_to_24")); out["held"] = bool(z < e / 2); return out


def rewriter():
    I = rows("improver.jsonl")
    if not I: return None
    cells = {}
    for r in I: cells.setdefault((r["brain"], r["parent"], r["evolved"]), {}).setdefault(r["driver"], []).append(r["score"])
    keys = sorted({k[:2] for k in cells}); keys = [k for k in keys if (*k, True) in cells and (*k, False) in cells]
    def one(boot):
        d = []
        for k in keys:
            e = list(cells[(*k, True)].values()); s = next(iter(cells[(*k, False)].values()))
            if boot: e = [e[i] for i in rng.integers(0, len(e), len(e))]; e = [np.array(x)[rng.integers(0, len(x), len(x))] for x in e]; s = np.array(s)[rng.integers(0, len(s), len(s))]
            d.append(np.mean([np.mean(x) for x in e]) - np.mean(s))
        return np.mean(d)
    m = one(False); q = np.percentile([one(True) for _ in range(8000)], [2.5, 97.5]); by = {f"{k[0].split('/')[-1]}, {'mid' if any(r['mid'] and r['parent'] == k[1] for r in I) else 'seed'} parent": [round(float(np.mean([x for v in cells[(*k, e)].values() for x in v])), 3) for e in (False, True)] for k in keys}
    return dict(tries=len(I), evolved_minus_seed=r3([m, *q]), seed_then_evolved=by, calls={str(e): round(float(np.mean([r["big"] for r in I if r["evolved"] == e])), 2) for e in (False, True)}, trials={str(e): round(float(np.mean([r["trial"] for r in I if r["evolved"] == e])), 2) for e in (False, True)}, held=bool(q[0] <= 0 <= q[1]))


if __name__ == "__main__":
    o = dict(A=size_or_skill(), B=explosive(), C=rewriter()); (R / "results/verdict_more.json").write_text(json.dumps(o, indent=1)); print(json.dumps(o, indent=1))
