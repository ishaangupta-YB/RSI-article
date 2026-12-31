"""Model servers for the small frozen model. Local, plus optional E2B sandboxes that hold no keys and see only prompts."""
import json, os, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
LLAMA = "4a1463166047b40dcb533ef91d66d15a485e9f75"      # llama.cpp commit
MODEL = "Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF/resolve/main/qwen2.5-coder-0.5b-instruct-q8_0.gguf"
SHA = "e1a77721fa97d412f121878223eec81fb4ae6f271e18f922d746711f67b344d1"
NAME, CPU, MEM, SLOTS = "critical-size-server", 8, 8192, 32
SERVE = "curl -sL -o /tmp/m.gguf https://huggingface.co/" + MODEL + " && echo " + SHA + " /tmp/m.gguf | sha256sum -c && exec /srv/llama.cpp/build/bin/llama-server -m /tmp/m.gguf -c {c} -np {n} -t {t} -b 512 -ub 512 --cache-ram 0 --host 0.0.0.0 --port 8080 --no-webui"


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


def _detach(sandbox, cmd):
    """Start a server that does not depend on the connection of whoever started it."""
    sandbox.files.write("/tmp/run.sh", "#!/bin/bash\n" + cmd + "\n"); sandbox.commands.run("setsid nohup bash /tmp/run.sh > /tmp/log 2>&1 < /dev/null & sleep 0.2", timeout=30)


def one(_=0):
    """Start one server. A sandbox may live for one hour."""
    from e2b import Sandbox
    s = Sandbox.create(NAME, api_key=os.environ["SANDBOX_KEY"], timeout=3600, metadata={"job": NAME})
    _detach(s, SERVE.format(c=SLOTS * 2048, n=SLOTS, t=CPU))
    u = f"https://{s.get_host(8080)}"
    if ready(u): return u
    s.kill(); raise RuntimeError("server did not start")


def start(n):
    with ThreadPoolExecutor(8) as ex: return list(ex.map(one, range(n)))


POOL = Path("/tmp/critical-size-pool.json")


def keep(n, life=3000):
    """Run as its own process. Keeps n worker servers up and lists in POOL only those that answered a health check just now. It holds no memory of its own,
    so it can be restarted at any time. Write a new number to POOL.n to grow or shrink. POOL.extra lists other servers, such as one on this machine."""
    from datetime import datetime, timezone
    from e2b import Sandbox, SandboxQuery
    key = os.environ["SANDBOX_KEY"]; want = POOL.with_suffix(".n"); want.write_text(str(n)); coming, lock, pool = [0], threading.Lock(), ThreadPoolExecutor(24)

    def add():
        try: one()
        except Exception as e: print(time.strftime("%H:%M:%S", time.gmtime()), "fleet:", repr(e)[:150], flush=True); time.sleep(20)
        finally:
            with lock: coming[0] -= 1

    def alive(u):
        try: return b"ok" in urllib.request.urlopen(u + "/health", timeout=8).read()
        except Exception: return False
    while True:
        try:
            q, L = Sandbox.list(api_key=key, query=SandboxQuery(metadata={"job": NAME}), limit=100), []
            while q.has_next: L += q.next_items()
        except Exception as e: print("fleet list:", repr(e)[:100], flush=True); time.sleep(10); continue
        n = int(want.read_text() or 0); age = lambda b: (datetime.now(timezone.utc) - b.started_at).total_seconds()
        W = sorted((b for b in L if not (b.metadata or {}).get("brain")), key=age); U = [f"https://8080-{b.sandbox_id}.e2b.app" for b in W]; ok = [u for u, k in zip(U, pool.map(alive, U)) if k]
        up = dict(zip((b.sandbox_id for b in W), (u in ok for u in U)))
        for b in W:
            if not up[b.sandbox_id] and age(b) > 240: Sandbox.kill(b.sandbox_id, api_key=key)      # it had time to load and does not answer
        young = sum(age(b) < life and (up[b.sandbox_id] or age(b) <= 240) for b in W)            # includes servers that are still loading
        if young + coming[0] < n and len(L) + coming[0] < 20:
            with lock: coming[0] += 1
            threading.Thread(target=add, daemon=True).start()
        for b in W[n + 2:]: Sandbox.kill(b.sandbox_id, api_key=key)                     # the oldest go once enough younger ones exist
        x = POOL.with_suffix(".extra"); extra = [u for u in (x.read_text().split() if x.exists() else []) if alive(u)]
        POOL.with_suffix(".tmp").write_text(json.dumps(extra + ok)); POOL.with_suffix(".tmp").replace(POOL); time.sleep(4)


HOSTS = Path("/tmp/critical-size-hosts.json")
OWN = {   # small brains that the provider has put to sleep. Open weights, served by ourselves in 8 or 4 bits. File, servers, requests at once on each
    "meta-llama/Llama-3.2-3B-Instruct": ("unsloth/Llama-3.2-3B-Instruct-GGUF/resolve/main/Llama-3.2-3B-Instruct-Q8_0.gguf", 2, 4),
    "Qwen/Qwen3-4B-Instruct-2507": ("unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/main/Qwen3-4B-Instruct-2507-Q4_K_M.gguf", 3, 4),
    "Qwen/Qwen2.5-7B-Instruct": ("bartowski/Qwen2.5-7B-Instruct-GGUF/resolve/main/Qwen2.5-7B-Instruct-Q4_K_M.gguf", 1, 4),
    "meta-llama/Llama-3.1-8B-Instruct": ("bartowski/Meta-Llama-3.1-8B-Instruct-GGUF/resolve/main/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf", 1, 2),     # only for the skill test, its lines ran at the provider
    "openbmb/MiniCPM5-2B": ("openbmb/MiniCPM5-2B-GGUF/resolve/main/MiniCPM5-2B-Q8_0.gguf", 1, 4),
    "Qwen/Qwen2.5-Coder-7B-Instruct": ("bartowski/Qwen2.5-Coder-7B-Instruct-GGUF/resolve/main/Qwen2.5-Coder-7B-Instruct-Q4_K_M.gguf", 1, 4),
    "google/gemma-4-12B-it": ("google/gemma-4-12B-it-qat-q4_0-gguf/resolve/main/gemma-4-12b-it-qat-q4_0.gguf", 5, 1, "--no-repack -ub 128"),
    "Qwen/Qwen3.5-9B": ("unsloth/Qwen3.5-9B-GGUF/resolve/main/Qwen3.5-9B-Q4_K_M.gguf", 2, 3),
    "Qwen/Qwen3-VL-4B-Instruct": ("unsloth/Qwen3-VL-4B-Instruct-GGUF/resolve/main/Qwen3-VL-4B-Instruct-Q8_0.gguf", 2, 4),
}
WANT = Path("/tmp/critical-size-hosts.want")


def _host(b):
    from e2b import Sandbox
    f, _, n, *more = OWN[b]; s = Sandbox.create(NAME, api_key=os.environ["SANDBOX_KEY"], timeout=3600, metadata={"job": NAME, "brain": b})
    _detach(s, f"curl -sL -o /home/user/m.gguf https://huggingface.co/{f} && exec /srv/llama.cpp/build/bin/llama-server -m /home/user/m.gguf -c {8192 * n + 2048 * (n == 1)} -np {n} -t 8 --jinja --cache-ram 0 --host 0.0.0.0 --port 8080 --no-webui {' '.join(more)}")


def tend():
    """Run as its own process. Keeps the servers of the brains named in WANT up, replaces each before its hour ends, and lists the ones that answer in HOSTS. An empty WANT stops them all."""
    from datetime import datetime, timezone
    from e2b import Sandbox, SandboxQuery
    key = os.environ["SANDBOX_KEY"]; last = {}
    while True:
        try:
            q, L = Sandbox.list(api_key=key, query=SandboxQuery(metadata={"job": NAME}), limit=100), []
            while q.has_next: L += q.next_items()
            now = datetime.now(timezone.utc); age = lambda b: (now - b.started_at).total_seconds(); want = [b for b in (WANT.read_text().split() if WANT.exists() else []) if b in OWN]; H = {}; total = len(L)
            for b in L:
                n = (b.metadata or {}).get("brain")
                if n and n not in want: Sandbox.kill(b.sandbox_id, api_key=key)
            for n in want:
                S = sorted((b for b in L if (b.metadata or {}).get("brain") == n), key=age); H[n] = []; fresh = 0
                for b in S:
                    u = f"https://8080-{b.sandbox_id}.e2b.app"
                    try: up = b"ok" in urllib.request.urlopen(u + "/health", timeout=8).read()
                    except Exception: up = False
                    if up and age(b) < 3000: H[n].append(u)                       # the last ten minutes only finish what they have
                    if not up and age(b) > 600: Sandbox.kill(b.sandbox_id, api_key=key); print("killed", n, round(age(b)), flush=True); continue
                    fresh += age(b) < 2700
                for _ in range(OWN[n][1] - fresh):
                    if total < 20: _host(n); total += 1; print(time.strftime("%H:%M:%S", time.gmtime()), "started", n, flush=True)
            if H != last: HOSTS.with_suffix(".tmp").write_text(json.dumps(H)); HOSTS.with_suffix(".tmp").replace(HOSTS); last = H; print(time.strftime("%H:%M:%S", time.gmtime()), {k: len(v) for k, v in H.items()}, flush=True)
        except Exception as e: print(time.strftime("%H:%M:%S", time.gmtime()), "tend:", repr(e)[:150], flush=True)
        time.sleep(10)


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
    if sys.argv[1] == "tend": tend()
    if sys.argv[1] == "stop": print("stopped", stop())
