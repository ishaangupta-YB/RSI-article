"""LLM inventors: free models rewrite the improver's source code. Every call is logged.

Hard rules enforced in code: only model ids ending in ':free', a stop when the free quota is used up
or any money has been spent, a ledger entry
for every attempt including failures, and an AST whitelist before anything is compiled.
"""
import ast, json, os, re, threading, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "results" / "llm_ledger.jsonl"
URL = "https://openrouter.ai/api/v1/"
_lock = threading.Lock()


def quota():
    r = urllib.request.Request(URL + "key", headers={"Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"]})
    d = json.load(urllib.request.urlopen(r, timeout=30))["data"]
    return d["free_model_daily_requests"]["remaining"], d["usage"]


def call(model, prompt, tag, max_tokens=24000, timeout=900):
    assert model.endswith(":free"), "free models only"
    left, usd = quota()
    if left <= 0 or usd > 0:
        return dict(ok=False, error="daily quota used up", text="")
    body = dict(model=model, messages=[{"role": "user", "content": prompt}], max_tokens=max_tokens,
                temperature=0.9, reasoning={"effort": "low"})
    req = urllib.request.Request(URL + "chat/completions", json.dumps(body).encode(),
                                 {"Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"],
                                  "Content-Type": "application/json"})
    rec = dict(t=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), model=model, tag=tag, prompt=prompt)
    t0 = time.time()
    try:
        d = json.load(urllib.request.urlopen(req, timeout=timeout))
        if "choices" not in d:
            rec.update(ok=False, error=str(d.get("error"))[:300])
        else:
            c = d["choices"][0]
            rec.update(ok=True, text=c["message"].get("content") or "", finish=c.get("finish_reason"),
                       usage={k: d.get("usage", {}).get(k) for k in ("prompt_tokens", "completion_tokens", "cost")})
    except urllib.error.HTTPError as e:
        msg = re.sub(r"user_\w+", "<user>", e.read().decode(errors="replace"))[:200]
        rec.update(ok=False, error=f"HTTP {e.code} {msg}")
    except Exception as e:
        rec.update(ok=False, error=repr(e)[:200])
    rec["seconds"] = round(time.time() - t0, 1)
    with _lock:
        LEDGER.parent.mkdir(exist_ok=True)
        with open(LEDGER, "a") as f:
            f.write(json.dumps(rec) + "\n")
    return rec


ALLOWED_ATTR_ROOTS = {"np", "S", "X", "F", "u", "x0", "order"}
BANNED = (ast.Import, ast.ImportFrom, ast.With, ast.Try, ast.ClassDef, ast.Lambda, ast.AsyncFunctionDef,
          ast.Global, ast.Nonlocal, ast.Raise, ast.Delete)
OK_CALLS = {"range", "min", "max", "abs", "len", "int", "float", "round", "enumerate", "njit", "bool"}


def validate(src):
    """Return None if the source is acceptable, else the reason it is not."""
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return f"syntax: {e}"
    fns = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    if not {"init", "ask", "tell"} <= fns:
        return "missing init/ask/tell"
    for top in tree.body:
        if not isinstance(top, (ast.FunctionDef, ast.Assign, ast.Expr)):
            return f"top-level {type(top).__name__} not allowed"
    for n in ast.walk(tree):
        if isinstance(n, BANNED):
            return f"{type(n).__name__} not allowed"
        if isinstance(n, ast.Name) and n.id.startswith("_"):
            return "underscore names not allowed"
        if isinstance(n, ast.Attribute):
            if n.attr.startswith("_"):
                return "underscore attributes not allowed"
            if n.attr in ("seed", "load", "save", "fromfile", "tofile", "memmap", "lib", "ctypeslib", "f2py"):
                return f"np.{n.attr} not allowed"
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id not in OK_CALLS | fns:
            return f"call to {n.func.id} not allowed"
    return None


def extract(text):
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text or "", re.S)
    if not blocks:
        return None
    src = max(blocks, key=len)
    return "\n".join(l for l in src.splitlines() if not re.match(r"\s*(import|from)\s", l))
