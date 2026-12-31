"""EXPLORATORY. Do improved agents lose answers that have more than one line? A stand-in worker always returns a program that prints a correct 2 x 2 grid."""
import json, sys, warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
warnings.filterwarnings("ignore")
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from lab import jail
F = "`" * 3; REPLY = f"{F}python\nprint('1 2')\nprint('3 4')\n{F}"; T = [dict(task="Given a square matrix, your job is to rotate it clockwise.\n\nRotate the matrix below by 90 degrees clockwise:\n2 4\n1 3", expected="1 2\n3 4")]
if __name__ == "__main__":
    L = [json.loads(l) for f in ("lines.jsonl", "lines_more.jsonl") for l in open(R / "results" / f)]; V = sorted({l["final"] for l in L if l["arm"] in ("judged", "frozen") and l["end"] - l["start"] >= .1})
    def one(v): return v, jail.solve((R / f"results/versions/{v}.py").read_text(encoding="utf-8"), T, lambda *a: REPLY)[0]
    with ThreadPoolExecutor(6) as ex: O = dict(ex.map(one, V))
    out = dict(agents=len(O), kept_both_lines=sum(r["correct"] for r in O.values()), one_line=sum(r["got"].strip() in ("1 2", "3 4") for r in O.values()), other={v: (r["got"], r["error"]) for v, r in O.items() if not r["correct"] and r["got"].strip() not in ("1 2", "3 4")})
    (R / "results/one_line.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))
