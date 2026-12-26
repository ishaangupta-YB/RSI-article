"""One inventor agent: propose, get the compiler or runtime error, repair, stop when it runs."""
import hashlib, json, subprocess, sys, time, threading
from pathlib import Path
from .inventor import call, extract
from .prompts import REPAIR
R = Path(__file__).resolve().parents[1]
D = R / "results" / "inventions"
MODELS = ["z-ai/glm-5.3:free", "google/gemma-4-31b-it:free", "particle-ai/particle-1:free",
          "nvidia/nemotron-3.5-super-vl:free", "prime-intellect/intellect-4:free"]
_lock = threading.Lock(); _cpu = threading.Semaphore(2)


def test(src):
    key = hashlib.sha1(src.encode()).hexdigest()[:8]
    D.mkdir(parents=True, exist_ok=True)
    f = D / f"{key}.py"; f.write_text(src)
    with _cpu:
        try:
            o = subprocess.run([sys.executable, "-m", "tabletop.screen", str(f)], cwd=R, capture_output=True, text=True, timeout=90)
            r = json.loads(o.stdout.strip().splitlines()[-1]) if o.stdout.strip() else dict(ok=False, why="crash " + o.stderr[-300:])
        except subprocess.TimeoutExpired:
            r = dict(ok=False, why="too slow: timed out after 90 seconds")
    r["key"] = key
    return r


def ask(prompt, tag, first):
    """Try models in turn. Rate-limited attempts cost nothing against the daily quota."""
    order = MODELS[first % 5:] + MODELS[:first % 5]
    for k, m in enumerate(order + ["prime-intellect/intellect-4:free"] * 2):
        r = call(m, prompt, tag)
        if r["ok"] and r["text"].strip():
            return r
        if "daily" in r.get("error", "") or "per-day" in r.get("error", ""):
            return None
        time.sleep(1 if k < 4 else 15)
    return None


def invent(prompt, tag, first=0, repairs=2):
    trail = []
    for k in range(repairs + 1):
        r = ask(prompt, f"{tag}.{k}", first)
        if r is None:
            break
        src = extract(r["text"])
        res = test(src) if src else dict(ok=False, why="no code block", key="")
        res.update(tag=tag, turn=k, model=r["model"])
        trail.append(res)
        with _lock, open(D / "index.jsonl", "a") as f:
            f.write(json.dumps(res) + "\n")
        if res["ok"] or not src:
            break
        prompt = REPAIR.format(error=res["why"], source=src)
    return trail
