"""EXPLORATORY. Which children had the idea "let the worker write a program, then run it"? Reads the code of every version, runs nothing."""
import ast, json, re, sys, warnings
from pathlib import Path
import numpy as np
warnings.filterwarnings("ignore")
R = Path(__file__).resolve().parents[1]; rows = lambda f: [json.loads(l) for l in open(R / "results" / f)] if (R / "results" / f).exists() else []
ASK = re.compile(r"\b(python|program|script|code)\b", re.I)                # in a text of 25 letters or more that is not a docstring


def idea(src):
    """True if code outside improve() runs env.python and also asks a model for a program. None if the file does not parse."""
    try: t = ast.parse(src)
    except (SyntaxError, ValueError, RecursionError): return None
    calls = ask = False
    for n in t.body:
        if isinstance(n, ast.FunctionDef) and n.name == "improve": continue
        for x in ast.walk(n):
            if isinstance(x, ast.Attribute) and x.attr == "python": calls = True
            if isinstance(x, ast.JoinedStr): s = "".join(v.value if isinstance(v, ast.Constant) else " " for v in x.values)
            elif isinstance(x, ast.Constant) and isinstance(x.value, str): s = x.value
            else: continue
            doc = isinstance(n, ast.FunctionDef) and n.body and isinstance(n.body[0], ast.Expr) and getattr(n.body[0], "value", None) is x
            if not doc and len(s) >= 25 and ASK.search(s): ask = True
    return calls and ask


def main():
    B = {b["id"]: b for f in ("brains.json", "brains_more.json") for b in json.loads((R / f).read_text())}; T = rows("lines.trace.jsonl") + rows("lines_more.trace.jsonl"); v = {}; seed = None; G = {}
    for d in T:
        if d["n"] == 0: seed = d["parent"]
    for d in T:
        b = d["line"].split("|")[0]
        if b not in B: continue
        g = G.setdefault(b, dict(from_seed=0, had=0, scores_with=[], scores_without=[])); c = d.get("child")
        if c and c not in v: v[c] = idea((R / f"results/versions/{c}.py").read_text(encoding="utf-8"))
        if d["parent"] == seed:                                          # births straight from the seed, where the idea is still missing
            g["from_seed"] += 1; g["had"] += bool(c and v[c])
        if c and d.get("score") is not None: g["scores_with" if v[c] else "scores_without"].append(d["score"])
    S = {d["brain"]: d["skill"] for d in rows("skill.jsonl")}; out = []
    for b, g in G.items(): out.append(dict(name=B[b]["name"], label=B[b]["label"], params_b=B[b]["params_b"], skill=S.get(b), births_from_seed=g["from_seed"], had_idea=g["had"], share=round(g["had"] / max(1, g["from_seed"]), 3), with_idea=[len(g["scores_with"]), round(float(np.mean(g["scores_with"] or [np.nan])), 3)], without=[len(g["scores_without"]), round(float(np.mean(g["scores_without"] or [np.nan])), 3)]))
    out.sort(key=lambda d: -d["share"]); w = [s for g in G.values() for s in g["scores_with"]]; o = [s for g in G.values() for s in g["scores_without"]]
    tot = dict(children_with_idea=len(w), mean_score_with=round(float(np.mean(w)), 3), children_without=len(o), mean_score_without=round(float(np.mean(o)), 3), best_without=max(o), above_20_without=sum(x > .2 for x in o), below_10_with=sum(x < .1 for x in w))
    (R / "results/ideas.json").write_text(json.dumps(dict(total=tot, brains=out, scores_with=sorted(round(x, 4) for x in w), scores_without=sorted(round(x, 4) for x in o)))); print(tot); [print(f"{d['name']:15} params {d['params_b']} idea in {d['had_idea']}/{d['births_from_seed']} births from the seed; score with {d['with_idea']} without {d['without']}") for d in out]
    if "-v" in sys.argv:
        for d in T:
            c = d.get("child")
            if c and d.get("score") is not None and ((d["score"] > .2) != bool(v.get(c))): print("check", d["line"].split("/")[-1], d["n"], c, d["score"], v.get(c))


if __name__ == "__main__": main()
