"""EXPLORATORY. The skill test wants the bare answer. This grades the same recorded programs again and also forgives a sentence around the answer.
No model is called. It shows whether the line depends on how strict the format rule is."""
import json, re, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from lab import jail, models, tasks
rows = lambda f: [json.loads(l) for l in open(R / "results" / f)]


def bare(s):
    """'The final answer is $42$.' becomes '42'. Text without such a lead-in stays as it is."""
    m = re.search(r"(?:answer|result|output)\b[^\n]*?(?:\bis\b|=|:)\s*:?\s*(.*)", s, re.I | re.S); return re.sub(r"\.\s*$", "", (m[1] if m else s).strip()).strip().strip("$*").strip()


if __name__ == "__main__":
    T = [t for s in tasks.splits() for t in tasks.make(s, 50_000, 1)]; src = (R / "seed/coder.py").read_text(); L = rows("skill.ledger.jsonl"); out = {}
    for d in rows("skill.jsonl"):
        say = {x["prompt"]: x["reply"] for x in L if x["brain"] == d["brain"] and x.get("reply") is not None}; miss = []
        def small(p, *a):
            if p not in say: miss.append(p); return ""
            return say[p]
        f = models.Small() if d["brain"].startswith("local:") else small
        r = jail.solve(src, T, f); strict = [bool(x["correct"]) for x in r]; soft = [a or (isinstance(x["got"], str) and tasks.correct(bare(x["got"]), t["expected"])) for a, x, t in zip(strict, r, T)]
        out[d["name"]] = dict(recorded=round(d["skill"], 3), strict=round(sum(strict) / len(T), 3), lenient=round(sum(soft) / len(T), 3), missing=len(miss)); print(d["name"], out[d["name"]], flush=True)
    (R / "results/skill_lenient.json").write_text(json.dumps(out, indent=1))
