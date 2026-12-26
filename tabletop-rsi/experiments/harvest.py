"""First-round inventions: several agents, one direction each, from the same starting source. Usage: harvest.py TAG N"""
import sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from tabletop.agent import invent
from tabletop.inventor import quota
from tabletop.prompts import INVENT, DIRECTIONS
from tabletop.opt_v0 import SOURCE
def job(i):
    p = INVENT.format(score=-1.38, tuned=-2.48, source=SOURCE.strip(), extra="", direction=DIRECTIONS[i % 6])
    return invent(p, f"{sys.argv[1]}{i}", first=i)
if __name__ == "__main__":
    with ThreadPoolExecutor(6) as ex:
        for x in ex.map(job, range(int(sys.argv[2]))): print([(r["model"].split("/")[0], r["ok"], r.get("p0") or r["why"][:200]) for r in x], flush=True)
    print("remaining, usd", quota())
