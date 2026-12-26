"""Screen one LLM-written improver in its own process: whitelist, compile with bounds checks, score.
Usage: python -m tabletop.screen FILE  -> one JSON line."""
import json, re, sys, time
import numpy as np
from .core import world, make_tasks, per_task, build_selfapply
from .inventor import validate


def essence(msg):
    """Numba errors are pages long. Keep the lines a programmer would look at."""
    msg = re.sub(r"\x1b\[[0-9;]*m", "", msg)
    L = [l.strip() for l in msg.splitlines() if l.strip()]
    keep = [l for l in L if re.search(r"^(Unknown|No implementation|Invalid|Cannot|cannot|NameError|There are|>>>|File \"<improver>|non-precise|Untyped|The function)|got an unexpected|not defined|unsupported|Use of", l)]
    return " | ".join(dict.fromkeys(keep or L))[:700]


def screen(src):
    why = validate(src)
    if why:
        return dict(ok=False, why=why)
    if not re.search(r"^D\s*=", src, re.M):
        return dict(ok=False, why="the source must define D = <int> at top level")
    t = time.time()
    try:
        w = world(0.15, src, boundscheck=True)
        D = w["D"]
        if not 4 <= D <= 56:
            return dict(ok=False, why=f"D={D} out of range")
        u = np.zeros(D)
        T = make_tasks(300, 700_000_001)
        t1 = time.time()
        s = per_task(w, u, T, 400, 3)
        ms = (time.time() - t1) / 300 * 1000
        # it must also survive being run on a genome-sized problem, which is what self-improvement needs
        path, _ = w["improve"](u, u, 80, *make_tasks(4, 700_000_002), 400, 5)
        if not (np.isfinite(s).all() and np.isfinite(path).all()):
            return dict(ok=False, why="non-finite output")
        return dict(ok=True, D=D, p0=float(-s.mean()), ms_per_task=round(ms, 3), compile_s=round(t1 - t, 1))
    except Exception as e:
        return dict(ok=False, why=type(e).__name__ + ": " + essence(str(e)))


if __name__ == "__main__":
    print(json.dumps(screen(open(sys.argv[1]).read())))
