"""Collects training data for the next phase. The best judged agent solves fresh open and judge tasks, and every call to the worker is kept with its verdict.
Rows with correct = true are ready for SFT. All rows, with the checkable answer, are ready as prompts and rewards for GRPO. Sealed kinds are never used."""
import json, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from lab import fleet, jail, models, tasks
if __name__ == "__main__":
    L = [json.loads(l) for f in ("lines.jsonl", "lines_more.jsonl") for l in open(R / "results" / f)]; E = {d["version"]: d["acc"] for d in map(json.loads, open(R / "results/exam.jsonl")) if d["set"] == "judge"}
    best = max({l["final"] for l in L if l["arm"] == "judged"} & set(E), key=E.get); src = (R / f"results/versions/{best}.py").read_text(encoding="utf-8"); small = models.Small(cache="/tmp/harvest.sqlite"); fleet.Follow(small)
    T = [t for s in ("open", "judge") for t in tasks.make(s, 70_000, int(sys.argv[1]))]; calls = {}

    def spy(prompt, system, temperature, max_tokens, nth):
        out = small(prompt, system, temperature, max_tokens, nth)
        for i, t in enumerate(T):
            if t["task"] in prompt: calls.setdefault(i, []).append(dict(system=system, prompt=prompt, temperature=temperature, reply=out)); break
        return out
    r = jail.solve(src, T, spy); out = R / "results/worker_training_data.jsonl"
    with open(out, "w") as f:
        for i, (t, x) in enumerate(zip(T, r)): f.write(json.dumps(dict(agent=best, family=t["family"], task=t["task"], expected=t["expected"], answer=x["got"], correct=x["correct"], calls=calls.get(i, [])), ensure_ascii=False) + "\n")
    print("agent", best, "tasks", len(T), "correct", sum(x["correct"] for x in r), "with calls", len(calls), out.stat().st_size // 1024, "KB")
