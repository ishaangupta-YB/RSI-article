"""Model servers for the small frozen model. Local, plus optional E2B sandboxes that hold no keys and see only prompts."""
import os, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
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


class Keeper:
    """Keeps n servers behind a Small client, and swaps each one before its hour is over."""
    def __init__(self, small, n, life=3000):
        self.small, self.life, self.on, self.count = small, life, True, 0
        self.t = [threading.Thread(target=self._keep, args=(i,), daemon=True) for i in range(n)]; [t.start() for t in self.t]

    def _keep(self, i):
        old = None; time.sleep(i * 0.5)
        while self.on:
            try: u = one()
            except Exception as e: print("fleet:", repr(e)[:150], flush=True); time.sleep(20); continue
            self.small.add(u); self.count += 1; born = time.time()
            if old: self.small.retire(old)
            old = u
            while self.on and time.time() - born < self.life + 40 * i and u not in self.small.gone: time.sleep(2)


def stop():
    """Stop only sandboxes this project started."""
    from e2b import Sandbox, SandboxQuery
    k = os.environ["SANDBOX_KEY"]; L = Sandbox.list(api_key=k, query=SandboxQuery(metadata={"job": NAME})).next_items()
    for b in L: Sandbox.kill(b.sandbox_id, api_key=k)
    return len(L)


if __name__ == "__main__":
    if sys.argv[1] == "build": print(build())
    if sys.argv[1] == "start": print("\n".join(start(int(sys.argv[2]))))
    if sys.argv[1] == "stop": print("stopped", stop())
