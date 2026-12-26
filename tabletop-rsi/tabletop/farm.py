"""Run a list of jobs on local cores and, if asked, on E2B sandboxes. Results append to a JSONL file."""
import json, os, sys, time, io, tarfile
from pathlib import Path
from multiprocessing import Pool
from concurrent.futures import ThreadPoolExecutor
ROOT = Path(__file__).resolve().parents[1]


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


def local(jobs, outfile, procs):
    with Pool(procs) as p, open(outfile, "a") as f:
        for r in p.imap_unordered(do, jobs, chunksize=1):
            f.write(json.dumps(r) + "\n"); f.flush()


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
        s = Sandbox.create(api_key=os.environ["SANDBOX_KEY"], timeout=3000)
        s.files.write("/home/user/b.tgz", _bundle())
        s.files.write("/home/user/jobs.json", json.dumps(jobs))
        s.commands.run(f"cd /home/user && tar xzf b.tgz && pip install -q numpy numba {PIP} 2>&1 | tail -1", timeout=300)
        s.commands.run("cd /home/user/rsi && python -m tabletop.farm /home/user/jobs.json /home/user/out.jsonl 2",
                       timeout=2900)
        txt = s.files.read("/home/user/out.jsonl")
        with open(outfile, "a") as f:
            f.write(txt)
        return k, len(txt.splitlines())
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
    chunks = [(k, rest[k::sandboxes], str(outfile)) for k in range(sandboxes)] if sandboxes else []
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
