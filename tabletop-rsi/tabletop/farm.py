"""Run a list of jobs on local cores and, if asked, on E2B sandboxes. Results append to a JSONL file."""
import json, os, sys, time, io, tarfile
from pathlib import Path
from multiprocessing import get_context
from threading import Lock
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"): os.environ.setdefault(_v, "1")    # workers fighting over BLAS threads ran 200x slower
ROOT = Path(__file__).resolve().parents[1]


LOCK = Lock()
REMOTE_PROCS = 2    # sandboxes have 473 MB; use 1 when jobs compile several programs
PIP = ""        # extra packages for the baselines


def do(job):
    sys.path.insert(0, str(ROOT))
    import importlib
    t = time.time()
    try:
        out = getattr(importlib.import_module("tabletop." + job["mod"]), job["fn"])(**job["args"])
        return dict(job=job["id"], out=out, sec=round(time.time() - t, 1))
    except Exception as e:
        return dict(job=job["id"], error=repr(e)[:400], sec=round(time.time() - t, 1))


def _group(jobs, outfile, procs):
    """One world per process tree. The first job compiles the world, then workers are forked and share that memory."""
    def put(r):
        with open(outfile, "a") as f:
            f.write(json.dumps(r) + "\n")
    put(do(jobs[0]))
    left = {j["id"]: j for j in jobs[1:]}
    for n in (procs, 1, 1):              # a killed worker breaks the pool instead of hanging it; retry with one
        if not left:
            break
        with ProcessPoolExecutor(n, mp_context=get_context("fork")) as p:
            fut = {p.submit(do, j): i for i, j in left.items()}
            for x in as_completed(fut):
                try:
                    put(x.result())
                    left.pop(fut[x])
                except BrokenProcessPool:
                    pass


def local(jobs, outfile, procs):
    """Groups of at most 16 jobs that share a compiled world."""
    g = {}
    for j in jobs:
        g.setdefault((j["mod"], str(j["args"].get("G")), str(j["args"].get("source"))), []).append(j)
    parts = [v[i:i + 16] for v in g.values() for i in range(0, len(v), 16)]
    many = [v for v in parts if len(v) > 2]
    for v in many:
        q = get_context("spawn").Process(target=_group, args=(v, outfile, procs)); q.start(); q.join()
    few, live = [v for v in parts if len(v) <= 2], []
    while few or live:                   # small groups: one process each, side by side
        live = [q for q in live if q.is_alive()]
        while few and len(live) < procs:
            q = get_context("spawn").Process(target=_group, args=(few.pop(0), outfile, 1)); q.start(); live.append(q)
        time.sleep(0.2)


def _bundle():
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:gz") as t:
        for x in (ROOT / "tabletop").glob("*.py"):
            t.add(x, f"rsi/tabletop/{x.name}")
    return b.getvalue()


def _sandbox(a):
    k, jobs, outfile = a
    from e2b import Sandbox
    s = None
    try:
        s = Sandbox.create(api_key=os.environ["SANDBOX_KEY"], timeout=3500)
        s.files.write("/home/user/b.tgz", _bundle())
        s.files.write("/home/user/jobs.json", json.dumps(jobs))
        s.commands.run(f"cd /home/user && tar xzf b.tgz && pip install -q numpy numba {PIP} 2>&1 | tail -1", timeout=300)
        s.commands.run(f"cd /home/user/rsi && touch /home/user/out.jsonl && (python -m tabletop.farm /home/user/jobs.json /home/user/out.jsonl {REMOTE_PROCS} > /home/user/log 2>&1; touch /home/user/done)",
                       background=True, timeout=0)
        seen, last, fails, end = 0, time.time(), 0, False
        while not end and time.time() - last < 900:       # results come home as they finish
            time.sleep(15)
            try:
                end = s.files.exists("/home/user/done")
                txt = s.files.read("/home/user/out.jsonl")
                fails = 0
            except Exception:
                fails += 1
                if fails > 8:
                    raise
                end = False
                continue
            txt = txt[:txt.rfind("\n") + 1]
            if len(txt) > seen:
                with LOCK, open(outfile, "a") as f:
                    f.write(txt[seen:])
                seen, last = len(txt), time.time()
        return k, f"{seen} bytes, finished {end}"
    except Exception as e:
        return k, f"FAILED {type(e).__name__} {str(e)[:200]}"
    finally:
        if s is not None:
            s.kill()


def run(jobs, outfile, sandboxes=0, local_procs=4):
    """Skip finished jobs, split the rest in proportion to cores, rerun whatever failed remotely."""
    outfile = Path(outfile)
    outfile.parent.mkdir(exist_ok=True)
    done = load(outfile)
    jobs = [j for j in jobs if j["id"] not in done]
    if not jobs:
        return load(outfile)
    # neighbours in the list share a compiled world, so deal contiguous chunks
    share = local_procs / (local_procs + 2 * sandboxes)
    nl = max(int(len(jobs) * share), 1 if local_procs else 0)
    mine, rest = jobs[:nl], jobs[nl:]
    size = -(-len(rest) // sandboxes) if sandboxes else 0
    chunks = [(k, rest[k * size:(k + 1) * size], str(outfile)) for k in range(sandboxes)] if rest and sandboxes else []
    with ThreadPoolExecutor(max(len(chunks), 1)) as ex:
        fut = [ex.submit(_sandbox, c) for c in chunks if c[1]]
        if mine:
            local(mine, outfile, local_procs)
        for x in fut:
            print("sandbox", x.result(), flush=True)
    done = load(outfile)
    left = [j for j in jobs if j["id"] not in done]
    if left:
        print("rerunning locally:", len(left), flush=True)
        local(left, outfile, local_procs)
    return load(outfile)


def load(outfile):
    r = {}
    if Path(outfile).exists():
        for line in open(outfile):
            d = json.loads(line)
            if "out" in d:
                r[d["job"]] = d["out"]
    return r


if __name__ == "__main__":
    local(json.load(open(sys.argv[1])), sys.argv[2], int(sys.argv[3]))
