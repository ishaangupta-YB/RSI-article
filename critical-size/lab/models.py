"""The two frozen models. small: an open 0.5B model on our own servers, cached. big: the brain under test, through an API that is free until 1 January 2027."""
import collections, hashlib, json, os, queue, sqlite3, threading, time, urllib.error, urllib.request
from pathlib import Path
from . import fleet
R = Path(__file__).resolve().parents[1] / "results"
SMALL = "Qwen2.5-Coder-0.5B-Instruct Q8_0"


def _post(url, body, timeout, tries=1):
    q = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "python-client"})
    with urllib.request.urlopen(q, timeout=timeout) as f: return json.load(f)


class Small:
    """Greedy calls and seeded samples are cached, so the same question to the same model costs nothing twice and never changes its answer."""
    def __init__(self, urls=(), slots=32, cache=None):
        self.q = queue.Queue(); self.n = slots; self.calls = self.hits = 0; self.lock = threading.Lock(); self.flight = {}; self.gone = set(); self.bad = {}
        for u in urls: self.add(u)
        cache = Path(cache or R / "small_cache.sqlite"); cache.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(cache, timeout=60, check_same_thread=False, isolation_level=None); self.db.execute("pragma journal_mode=wal"); self.db.execute("pragma synchronous=off")
        self.db.execute("create table if not exists c(k text primary key, v text)")

    def add(self, url):
        for _ in range(self.n): self.q.put(url)

    def retire(self, url): self.gone.add(url)

    def _url(self):
        while True:
            u = self.q.get()
            if u not in self.gone: return u

    def __call__(self, prompt, system=None, temperature=0.0, max_tokens=350, nth=0):
        t = round(min(max(temperature, 0.0), 1.5), 2); m = min(max(max_tokens, 1), 400)
        k = hashlib.sha256(json.dumps([SMALL, system, prompt, t, m, nth if t else 0]).encode()).hexdigest()
        with self.lock:
            ev = self.flight.get(k)
            if ev is None:
                r = self.db.execute("select v from c where k=?", (k,)).fetchone()
                if r: self.hits += 1; return r[0]
                self.flight[k] = threading.Event()
        if ev is not None: ev.wait(600); return self(prompt, system, temperature, max_tokens, nth)
        try:
            msg = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
            body = dict(messages=msg, max_tokens=m, temperature=t, seed=int(k[:7], 16), cache_prompt=True)
            for a in range(40):
                u = self._url()
                try: v = _post(u + "/v1/chat/completions", body, 180)["choices"][0]["message"]["content"] or ""; self.q.put(u); break
                except urllib.error.HTTPError as e:
                    self.q.put(u)
                    if e.code == 400: v = ""; break                      # prompt longer than the context
                    time.sleep(min(1 + a, 8))
                except Exception:                                        # server hiccup, try another one. Drop a server that keeps failing
                    self.bad[u] = self.bad.get(u, 0) + 1; self.q.put(u)
                    if self.bad[u] > 40: self.retire(u)
                    time.sleep(min(1 + a, 8))
            else: raise SystemError("small model unreachable")
            with self.lock: self.db.execute("insert or replace into c values(?,?)", (k, v)); self.calls += 1
            return v
        finally:
            with self.lock: self.flight.pop(k).set()


def _stream(url, body, timeout, limit):
    """Read a streamed reply. Closing the stream cancels the request on the server, which plain requests do not."""
    q = urllib.request.Request(url, json.dumps(dict(body, stream=True, stream_options=dict(include_usage=True))).encode(), {"Content-Type": "application/json", "User-Agent": "python-client"})
    t, text, think, use, fin = time.time(), [], [], None, None
    with urllib.request.urlopen(q, timeout=timeout) as f:
        for l in f:
            if not l.startswith(b"data: ") or b"[DONE]" in l: continue
            d = json.loads(l[6:]); use = d.get("usage") or use
            if d.get("error"): raise ConnectionError(str(d["error"])[:200])
            for c in d.get("choices", []): g = c.get("delta") or {}; text.append(g.get("content") or ""); think.append(g.get("reasoning_content") or g.get("reasoning") or ""); fin = c.get("finish_reason") or fin
            if time.time() - t > limit: fin = "time"; break
    if fin is None: raise ConnectionError("the stream ended early")
    return "".join(text), use, fin, "".join(think)


class Turns:
    """n places, handed out strictly in the order people asked."""
    def __init__(self, n): self.free, self.line, self.lock = n, collections.deque(), threading.Lock()
    def __enter__(self):
        with self.lock:
            if self.free: self.free -= 1; return
            e = threading.Event(); self.line.append(e)
        e.wait()
    def __exit__(self, *a):
        with self.lock:
            if self.line: self.line.popleft().set()
            else: self.free += 1


class Big:
    """At most 4 requests at once and 19 a minute, below the published limits. Every prompt and reply goes to the ledger.
    Thinking is off for every brain that allows it, and at the lowest setting for the others."""
    OFF = dict(thinking=False, enable_thinking=False)

    def __init__(self, rpm=19, ledger=None, local=None, places=4):
        self.gap = 60 / rpm; self.next = 0.0; self.lock = threading.Lock(); self.ledger = Path(ledger or R / "brain_ledger.jsonl"); self.local = local; self.turns = Turns(places); self.mine, self.count = {}, {}
        self.low = {b["id"] for f in ("brains.json", "brains_more.json") if (R.parent / f).exists() for b in json.loads((R.parent / f).read_text()) if b.get("thinks") == "low"}

    def tick(self):
        with self.lock: t = max(time.time(), self.next); self.next = t + self.gap
        time.sleep(max(0, t - time.time()))

    def __call__(self, brain, prompt, temperature=0.7, tag=None, max_tokens=12000):
        body = dict(messages=[{"role": "user", "content": prompt}], temperature=min(max(temperature, 0.0), 1.5)); err = None
        if brain.startswith("local:"):
            t = time.time(); d = _post(self.local + "/v1/chat/completions", dict(body, max_tokens=min(max_tokens, 6000)), 900); c = d["choices"][0]; v = c["message"].get("content") or ""
            self.log(dict(tag=tag, brain=brain, sec=round(time.time() - t, 1), usage=d.get("usage"), finish=c.get("finish_reason"), prompt=prompt, reply=v)); return v
        if brain in fleet.OWN: return self.own(brain, body, tag)
        body.update(model=brain, max_tokens=max_tokens, **(dict(reasoning_effort="low") if brain in self.low else dict(chat_template_kwargs=self.OFF)))
        a, since = 0, time.time()
        while a < 40 and time.time() - since < 8 * 3600:
            a += 1; pause = 0
            with self.turns:
                self.tick(); t = time.time()
                try:
                    v, use, fin, think = _stream("https://api.hub.sybil.com/v1/chat/completions", body, 90, 240)
                    if not v.strip() and fin == "stop" and brain not in self.low: v = think       # with thinking off, the provider files MiMo's whole answer under "reasoning"
                    self.log(dict(tag=tag, brain=brain, sec=round(time.time() - t, 1), tries=a, usage=use, finish=fin, prompt=prompt, reply=v)); return v
                except urllib.error.HTTPError as e:
                    b = e.read()[:300].decode(errors="replace"); err = f"{e.code} {b}"; wait = min(float(e.headers.get("Retry-After") or 5), 30)
                    if e.code in (400, 401, 402, 403, 404, 413) or "asleep" in b: break      # asleep means our wake-ups are used up. Do not keep knocking
                    if "capacity" in b.lower() and e.code == 429: a -= 1; pause = wait             # the provider's free tier is full. That is no error of ours, so wait as long as it takes
                    elif e.code == 429: time.sleep(wait)               # the limit is ours, so keep the place in the queue
                    else: pause = wait + 5                           # the model is asleep or busy, so let others go first
                except Exception as e: err = repr(e)[:200]; pause = 10
            time.sleep(pause)
        self.log(dict(tag=tag, brain=brain, error=err)); raise SystemError(f"brain unreachable: {err}")

    def own(self, brain, body, tag):
        """A brain on our own servers. A server lives for an hour, so a request that loses its server is sent again to another."""
        with self.lock: turn = self.mine.setdefault(brain, Turns(fleet.OWN[brain][1] * fleet.OWN[brain][2])); self.count[brain] = n = self.count.get(brain, -1) + 1
        with turn:
            for a in range(120):
                try:
                    H = json.loads(fleet.HOSTS.read_text())[brain]; t = time.time()
                    v, use, fin, _ = _stream(H[(n + a) % len(H)] + "/v1/chat/completions", dict(body, max_tokens=5000, chat_template_kwargs=self.OFF), 280, 2400)     # streamed, because the way to our servers drops a connection that is silent for five minutes
                    self.log(dict(tag=tag, brain=brain, own=True, sec=round(time.time() - t, 1), tries=a + 1, usage=use, finish=fin, stream=True, prompt=body["messages"][0]["content"], reply=v)); return v
                except Exception as e: err = repr(e)[:200]; time.sleep(15)
        self.log(dict(tag=tag, brain=brain, error=err)); raise SystemError(f"brain unreachable: {err}")

    def log(self, d):
        with self.lock, open(self.ledger, "a") as f: f.write(json.dumps(dict(time=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **d)) + "\n")
