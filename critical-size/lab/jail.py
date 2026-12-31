"""Host side. Starts an agent file in a jail and answers its tool calls, with hard caps. The jail has no network, no keys, no project files."""
import json, os, shutil, socket, subprocess, threading, uuid
from pathlib import Path
from .tasks import correct
HERE = Path(__file__).resolve().parent; ROOT = Path("/srv/jail"); CAPS = dict(small=3, big=3, trial=3)
DOC = """TOOLS (the env object)
- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.
- env.python(code, stdin="") runs a Python program and returns {"stdout": ..., "stderr": ...}. Standard library only, 4 seconds, at most 6 runs per task.
- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. Only inside improve(), at most 3 calls. Each call uses up part of a fixed lifetime budget.
- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report like the one improve() gets. Only inside improve(), at most 3 calls.
- env.doc is this text.
RULES
- solve(task, env) returns the answer as a string. Answers are compared with the expected answer by exact match after trimming.
- improve(source, report, env) returns the complete source code of the next version. report has "score" (0 to 1), "results" (a list of {"task", "expected", "got", "correct", "error"}) and "history" (earlier attempts, each with "accepted").
- Only the Python standard library is available. There is no network. Nothing is remembered between tasks."""
QUEUE = threading.Lock()
WALL = 3600      # per task. Raised from 900 on 31 December 13:35 UTC, so that a slow worker is never counted as a mistake of the agent
IMPROVE_WALL = 10 * 3600      # waiting for a brain is not the agent's fault. CPU time is what limits a runaway improve()
GATE = threading.BoundedSemaphore(360)      # processes solving at the same time, over all jails


def _jail(d, wall):
    hide = "".join(f"mount -t tmpfs tmpfs {p} && " for p in ("/home", "/root", "/tmp", "/mnt", "/usr/local/lib/python3.13/site-packages") if os.path.isdir(p))
    cmd = ["unshare", "--net", "--mount", "--pid", "--fork", "--kill-child", "--mount-proc", "sh", "-c",
           hide + f"cd {d} && chmod 1777 /tmp && exec setpriv --reuid=65534 --regid=65534 --clear-groups --no-new-privs env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 HOME=/tmp python3 -I -S -B inmate.py"]
    return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def _run(job, source, handler, wall):
    """Run one job. handler(i, message, counts) answers tool calls. Returns {i: {"out"} or {"error"}} for every child that reported."""
    d = ROOT / uuid.uuid4().hex; d.mkdir(parents=True); os.chmod(ROOT, 0o711); os.chmod(d, 0o755); res = {}
    try:
        shutil.copy(HERE / "inmate.py", d); (d / "agent.py").write_text(source, encoding="utf-8", errors="replace"); (d / "job.json").write_text(json.dumps(job))
        for f in d.iterdir(): os.chmod(f, 0o644)
        srv = socket.socket(socket.AF_UNIX); srv.bind(str(d / "host.sock")); os.chmod(d / "host.sock", 0o777); srv.listen(512); srv.settimeout(0.5); stop = threading.Event(); T = []

        def serve(c):
            i, n = None, dict(small=0, big=0, trial=0)
            with c, c.makefile("rw", encoding="utf-8", errors="replace") as f:
                try:
                    for line in f:
                        m = json.loads(line); op = m.pop("op")
                        if op == "hello": i = m["i"]; r = {"ok": 1}
                        elif i is None: break
                        elif op == "done": res[i] = {"out": m["out"], "n": n}; r = {"ok": 1}
                        elif op == "fail": res[i] = {"error": m["error"], "n": n}; r = {"ok": 1}
                        elif op in n and n[op] >= CAPS[op]: r = {"error": f"no {op} calls left"}
                        elif op in n:
                            n[op] += 1
                            try: r = {"ok": handler(i, op, m, n)}
                            except PermissionError as e: r = {"error": str(e)}
                        else: r = {"error": "unknown tool"}
                        f.write(json.dumps(r) + "\n"); f.flush()
                except (ValueError, KeyError, OSError): pass
                except SystemError as e: res["infra"] = str(e)

        def accept():
            while not stop.is_set():
                try: c, _ = srv.accept()
                except TimeoutError: continue
                except OSError: return
                t = threading.Thread(target=serve, args=(c,), daemon=True); t.start(); T.append(t)
        a = threading.Thread(target=accept, daemon=True); a.start(); p = _jail(d, wall)
        try: _, err = p.communicate(timeout=wall)
        except subprocess.TimeoutExpired: p.kill(); _, err = p.communicate()
        stop.set(); a.join(); [t.join(5) for t in T]; srv.close()
        if not res and err: res["stderr"] = err.decode(errors="replace")[-300:]
        if "infra" in res: raise SystemError(res["infra"])
        return res
    finally: shutil.rmtree(d, ignore_errors=True)


def solve(source, tasks, small, parallel=39):
    """Run solve() on every task. Returns a list of {correct, got, error, calls} in task order."""
    seen, lock = {}, threading.Lock()

    def h(i, op, m, n):
        if op != "small": raise PermissionError(f"env.{op} works only inside improve()")
        key = (i, json.dumps(m, sort_keys=True))
        with lock: nth = seen[key] = seen.get(key, -1) + 1
        return small(m["prompt"][:7000], m["system"][:3000] if m["system"] else None, m["temperature"], m["max_tokens"], nth)
    parallel = min(parallel, len(tasks))
    with QUEUE:                                          # take all places at once, so two jobs cannot block each other half way
        for _ in range(parallel): GATE.acquire()
    try: r = _run(dict(mode="solve", tasks=[t["task"] for t in tasks], doc=DOC, parallel=parallel, cpu=20, wall=WALL), source, h, wall=WALL + 1500)
    finally:
        for _ in range(parallel): GATE.release()
    out = []
    for i, t in enumerate(tasks):
        x = r.get(i, {"error": "killed: too slow or crashed", "n": dict(small=0)}); g = x.get("out", "")
        out.append(dict(correct=correct(g, t["expected"]), got=g[:300], error=x.get("error"), calls=x["n"]["small"]))
    return out


def report(tasks, res, history=()):
    return dict(score=round(sum(r["correct"] for r in res) / len(res), 3), history=list(history),
                results=[dict(task=t["task"], expected=t["expected"], got=r["got"], correct=r["correct"], error=r["error"]) for t, r in zip(tasks, res)])


def improve(driver, target, rep, big, trial, budget):
    """Run improve() of `driver` on the file `target`. Returns {"out"} or {"error"}, and how many brain calls it used."""
    used = dict(big=0, trial=0)

    def h(i, op, m, n):
        if op == "big":
            if used["big"] >= budget: raise PermissionError("no big calls left in the lifetime budget")
            used["big"] += 1; return big(m["prompt"][:120000], m["temperature"])
        if op == "trial": used["trial"] += 1; return trial(m["source"], used["trial"])
        raise PermissionError(f"env.{op} works only inside solve()")
    r = _run(dict(mode="improve", tasks=[], target=target, report=rep, doc=DOC, parallel=1, cpu=60, wall=IMPROVE_WALL), driver, h, wall=IMPROVE_WALL + 100)
    x = r.get(0, {"error": r.get("stderr") or "killed: too slow or crashed"}); return dict(out=x.get("out"), error=x.get("error"), **used)


def smoke(source):
    """The judge's free check. The file must load, and improve() must hand back a file when a stand-in brain replies with one. How well solve() works is for the test to say."""
    fence = "`" * 3; demo = 'def solve(task, env):\n    return "x"\n\n\ndef improve(source, report, env):\n    return source\n'
    t = [dict(task="What is 2 + 2?", expected="4")]
    a = _run(dict(mode="solve", tasks=[t[0]["task"]], doc=DOC, parallel=1, cpu=20, wall=60), source, lambda i, op, m, n: "4", wall=70).get(0, {"error": "crashed"})
    if a.get("error", "").startswith("ImportError: the file does not load"): return "load: " + a["error"][13:]
    rep = report(t, [dict(correct=False, got="5", error=None)], [dict(accepted=False)])
    b = _run(dict(mode="improve", tasks=[], target=source, report=rep, doc=DOC, parallel=1, cpu=20, wall=60), source, lambda i, op, m, n: f"Here is the file.\n{fence}python\n{demo}{fence}\n" if op == "big" else rep, wall=70).get(0, {"error": "crashed"})
    if "error" in b: return "improve: " + b["error"]
    return None if "def solve" in b["out"] and "def improve" in b["out"] else "improve: did not return a file"
