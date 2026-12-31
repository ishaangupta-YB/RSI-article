"""Runs INSIDE the jail. Loads one agent file and answers tasks, each in its own process. Every tool call goes to the host over a socket."""
import json, os, resource, signal, socket, subprocess, sys, time


class Env:
    def __init__(self, sock, doc): self._f = sock.makefile("rw", encoding="utf-8"); self.doc = doc; self._py = 0
    def _ask(self, **m):
        self._f.write(json.dumps(m) + "\n"); self._f.flush(); r = json.loads(self._f.readline())
        if "error" in r: raise RuntimeError(r["error"])
        return r["ok"]
    def small(self, prompt, temperature=0.0, max_tokens=350, system=None):
        return self._ask(op="small", prompt=str(prompt), temperature=float(temperature), max_tokens=int(max_tokens), system=None if system is None else str(system))
    def big(self, prompt, temperature=0.7): return self._ask(op="big", prompt=str(prompt), temperature=float(temperature))
    def trial(self, source): return self._ask(op="trial", source=str(source))
    def python(self, code, stdin=""):
        self._py += 1
        if self._py > 6: raise RuntimeError("no python runs left for this task")
        try: r = subprocess.run([sys.executable, "-I", "-S", "-c", str(code)], input=str(stdin), capture_output=True, text=True, timeout=4)
        except subprocess.TimeoutExpired: return {"stdout": "", "stderr": "timeout"}
        return {"stdout": r.stdout[:4000].strip(), "stderr": r.stderr[-1000:].strip()}


def load(path):
    ns = {"__name__": "agent", "__file__": "agent.py"}
    exec(compile(open(path, encoding="utf-8").read(), "agent.py", "exec"), ns)
    if not callable(ns.get("solve")) or not callable(ns.get("improve")): raise RuntimeError("solve() or improve() is missing")
    return ns


def child(job, i):
    os.setsid(); resource.setrlimit(resource.RLIMIT_CPU, (job["cpu"], job["cpu"])); resource.setrlimit(resource.RLIMIT_AS, (1 << 30,) * 2); resource.setrlimit(resource.RLIMIT_FSIZE, (1 << 23,) * 2)
    sys.stdout = sys.stderr = open(os.devnull, "w")
    s = socket.socket(socket.AF_UNIX); s.connect("host.sock"); e = Env(s, job["doc"]); e._ask(op="hello", i=i)
    try:
        try: ns = load("agent.py")
        except BaseException as x: raise ImportError("the file does not load, " + type(x).__name__ + ": " + str(x)[:300])
        if job["mode"] == "solve": out = ns["solve"](job["tasks"][i], e)
        else: out = ns["improve"](job["target"], job["report"], e)
        if not isinstance(out, str): out = "" if out is None else str(out)
        e._ask(op="done", out=out)
    except BaseException as x:
        try: e._ask(op="fail", error=(type(x).__name__ + ": " + str(x))[:400])
        except BaseException: pass
    os._exit(0)


def main():
    job = json.load(open("job.json", encoding="utf-8")); n = len(job["tasks"]) if job["mode"] == "solve" else 1
    todo, live = list(range(n))[::-1], {}
    while todo or live:
        while todo and len(live) < job["parallel"]:
            i = todo.pop(); pid = os.fork()
            if pid == 0: child(job, i)
            live[pid] = time.time()
        try: pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError: break
        if pid: live.pop(pid, None); continue
        for p, t in list(live.items()):
            if time.time() - t > job["wall"]:
                try: os.killpg(p, signal.SIGKILL)
                except ProcessLookupError: pass
                try: os.kill(p, signal.SIGKILL)
                except ProcessLookupError: pass
        time.sleep(0.01)


main()
