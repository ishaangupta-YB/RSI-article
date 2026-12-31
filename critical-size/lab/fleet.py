"""Model servers for the small frozen model. Local, plus optional E2B sandboxes that hold no keys and see only prompts."""
import json, os, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
LLAMA = "4a1463166047b40dcb533ef91d66d15a485e9f75"      # llama.cpp commit
MODEL = "Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF/resolve/main/qwen2.5-coder-0.5b-instruct-q8_0.gguf"
SHA = "e1a77721fa97d412f121878223eec81fb4ae6f271e18f922d746711f67b344d1"
NAME, CPU, MEM, SLOTS = "critical-size-server", 8, 8192, 32
SERVE = "curl -sL -o /tmp/m.gguf https://huggingface.co/" + MODEL + " && echo " + SHA + " /tmp/m.gguf | sha256sum -c && exec /srv/llama.cpp/build/bin/llama-server -m /tmp/m.gguf -c {c} -np {n} -t {t} -b 512 -ub 512 --host 0.0.0.0 --port 8080 --no-webui"


def build():
    from e2b import Template
    t = (Template().from_python_image("3.12").run_cmd("apt-get update -qq && apt-get install -y -qq cmake g++ git curl > /dev/null", user="root")
         .run_cmd(f"mkdir -p /srv && cd /srv && git clone -q https://github.com/ggml-org/llama.cpp && cd llama.cpp && git checkout -q {LLAMA} && cmake -B build -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON -DGGML_NATIVE=OFF -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF > /dev/null && cmake --build build -j8 --target llama-server > /dev/null && chmod -R a+rX /srv && ls -la /srv", user="root"))
    return Template.build(t, name=NAME, cpu_count=CPU, memory_mb=MEM, api_key=os.environ["SANDBOX_KEY"], on_build_logs=lambda l: print(str(l)[:160], flush=True))


def urls():
    """Addresses of the running servers of this project."""
    from e2b import Sandbox, SandboxQuery
    L = Sandbox.list(api_key=os.environ["SANDBOX_KEY"], query=SandboxQuery(metadata={"job": NAME})).next_items()
    return [f"https://8080-{b.sandbox_id}.e2b.app" for b in L]


def ready(url, secs=240):
    for _ in range(secs * 2):
        try:
            if b"ok" in urllib.request.urlopen(url + "/health", timeout=5).read(): return True
        except Exception: pass
        time.sleep(0.5)
    return False


def one(_=0):
    """Start one server. A sandbox may live for one hour."""
    from e2b import Sandbox
    s = Sandbox.create(NAME, api_key=os.environ["SANDBOX_KEY"], timeout=3600, metadata={"job": NAME})
    s.commands.run("(" + SERVE.format(c=SLOTS * 2048, n=SLOTS, t=CPU) + ") > /tmp/log 2>&1", background=True, timeout=0)
    u = f"https://{s.get_host(8080)}"
    if ready(u): return u
    s.kill(); raise RuntimeError("server did not start")


def start(n):
    with ThreadPoolExecutor(8) as ex: return list(ex.map(one, range(n)))


POOL = Path("/tmp/critical-size-pool.json")


def keep(n, life=3000):
    """Run as its own process. Keeps n sandbox servers up, swaps each before its hour is over, and lists the live ones in POOL.
    Write a new number to POOL.n to grow or shrink. Lines in POOL.extra are other servers, such as one on this machine."""
    want = POOL.with_suffix(".n"); want.write_text(str(n)); live, coming, lock = {}, [0], threading.Lock()

    def add():
        try: u = one(); live[u] = time.time()
        except Exception as e: print("fleet:", repr(e)[:150], flush=True); time.sleep(20)
        finally:
            with lock: coming[0] -= 1
    while True:
        n = int(want.read_text() or 0); now = time.time(); old = [u for u, t in live.items() if now - t > life]
        for u in [u for u, t in live.items() if now - t > life + 420]: live.pop(u)
        while len(live) - len(old) + coming[0] < n:
            with lock: coming[0] += 1
            threading.Thread(target=add, daemon=True).start()
        fresh = sorted((u for u in live if u not in old), key=live.get)[-n:] if n else []
        x = POOL.with_suffix(".extra"); extra = x.read_text().split() if x.exists() else []
        use = extra + (fresh if len(fresh) >= n else list(live)); POOL.with_suffix(".tmp").write_text(json.dumps(use)); POOL.with_suffix(".tmp").replace(POOL); time.sleep(3)


class Follow:
    """Adds and retires servers of a Small client as POOL changes."""
    def __init__(self, small): self.small, self.on, self.have = small, True, set(); threading.Thread(target=self._go, daemon=True).start()

    def _go(self):
        while self.on:
            try: now = set(json.loads(POOL.read_text()))
            except (OSError, ValueError): now = self.have
            for u in now - self.have: self.small.gone.discard(u); self.small.bad.pop(u, None); self.small.add(u)
            for u in self.have - now: self.small.retire(u)
            self.have = now; time.sleep(3)


def stop():
    """Stop only sandboxes this project started."""
    from e2b import Sandbox, SandboxQuery
    k = os.environ["SANDBOX_KEY"]; L = Sandbox.list(api_key=k, query=SandboxQuery(metadata={"job": NAME})).next_items()
    for b in L: Sandbox.kill(b.sandbox_id, api_key=k)
    return len(L)


if __name__ == "__main__":
    if sys.argv[1] == "build": print(build())
    if sys.argv[1] == "start": print("\n".join(start(int(sys.argv[2]))))
    if sys.argv[1] == "keep": keep(int(sys.argv[2]))
    if sys.argv[1] == "stop": print("stopped", stop())
