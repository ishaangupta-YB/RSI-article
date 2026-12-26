"""Discovery: 16 recursive lineages of 10 generations in five worlds, then the transplant factorial on them."""
import sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from tabletop import farm
WORLDS = (0.007, 0.015, 0.03, 0.06, 0.15)
SNAPS = (0, 2, 5, 10)
if __name__ == "__main__":
    sb = int(sys.argv[1]); t = time.time()
    J = [dict(id=f"L_{G}_{s}", mod="loop", fn="lineage", args=dict(G=G, arm="recursive", seed=s, gens=10))
         for G in WORLDS for s in range(16)]
    r = farm.run(J, "results/discovery_lineages.jsonl", sandboxes=sb)
    print("lineages", len(r), round(time.time() - t), flush=True)
    J = [dict(id=f"T_{G}_{s}", mod="loop", fn="transplant",
              args=dict(G=G, seed=s, snaps=[r[f"L_{G}_{s}"]["genomes"][k] for k in SNAPS])) for G in WORLDS for s in range(16)]
    r = farm.run(J, "results/transplant.jsonl", sandboxes=sb)
    print("transplants", len(r), round(time.time() - t), flush=True)
