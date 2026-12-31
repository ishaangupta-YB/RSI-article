"""The two frozen models. small: an open 0.5B model on our own servers, cached. big: the brain under test, through an API that is free until 1 January 2027."""
import hashlib, json, os, queue, sqlite3, threading, time, urllib.error, urllib.request
from pathlib import Path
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
        self.db = sqlite3.connect(cache, check_same_thread=False, isolation_level=None); self.db.execute("pragma journal_mode=wal"); self.db.execute("pragma synchronous=off")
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
            for a in range(12):
                u = self._url()
                try: v = _post(u + "/v1/chat/completions", body, 180)["choices"][0]["message"]["content"] or ""; self.q.put(u); break
                except urllib.error.HTTPError as e:
                    self.q.put(u)
                    if e.code == 400: v = ""; break                      # prompt longer than the context
                    time.sleep(1 + a)
                except Exception:                                        # server hiccup, try another one. Drop a server that keeps failing
                    self.bad[u] = self.bad.get(u, 0) + 1; self.q.put(u)
                    if self.bad[u] > 40: self.retire(u)
                    time.sleep(1 + a)
            else: raise SystemError("small model unreachable")
            with self.lock: self.db.execute("insert or replace into c values(?,?)", (k, v)); self.calls += 1
            return v
        finally:
            with self.lock: self.flight.pop(k).set()


class Big:
    """One request at a time per tick, below the published 20 a minute. Every prompt and reply goes to the ledger."""
    def __init__(self, rpm=19, ledger=None, local=None):
        self.gap = 60 / rpm; self.next = 0.0; self.lock = threading.Lock(); self.ledger = Path(ledger or R / "brain_ledger.jsonl"); self.local = local; self.slots = threading.BoundedSemaphore(4)      # the free plan runs 4 requests at once

    def tick(self):
        with self.lock: t = max(time.time(), self.next); self.next = t + self.gap
        time.sleep(max(0, t - time.time()))

    def __call__(self, brain, prompt, temperature=0.7, tag=None, max_tokens=20000):
        local = brain.startswith("local:"); url = (self.local if local else "https://api.hub.sybil.com") + "/v1/chat/completions"
        body = dict(messages=[{"role": "user", "content": prompt}], temperature=min(max(temperature, 0.0), 1.5), max_tokens=min(max_tokens, 6000) if local else max_tokens)
        if not local: body.update(model=brain, reasoning_effort="low", chat_template_kwargs=dict(enable_thinking=False))    # same settings for every brain. With full thinking the large ones spent 9,000 tokens and never wrote the file
        err = None
        for a in range(12):
            t = time.time()
            try:
                if local: d = _post(url, body, 900)
                else:
                    with self.slots: self.tick(); t = time.time(); d = _post(url, body, 420)
                c = d["choices"][0]; v = c["message"].get("content") or ""
                self.log(dict(tag=tag, brain=brain, sec=round(time.time() - t, 1), usage=d.get("usage"), finish=c.get("finish_reason"), prompt=prompt, reply=v)); return v
            except urllib.error.HTTPError as e:
                b = e.read()[:300].decode(errors="replace")
                if e.code == 400 and "reasoning_effort" in b and body.pop("reasoning_effort", None): continue      # some models have no such setting
                err = f"{e.code} {b}"; wait = float(e.headers.get("Retry-After") or 5 * (a + 1))
                if e.code in (400, 401, 402, 403, 404, 413): break
                time.sleep(min(wait, 90))
            except Exception as e: err = repr(e)[:200]; time.sleep(5 * (a + 1))
        self.log(dict(tag=tag, brain=brain, error=err)); raise SystemError(f"brain unreachable: {err}")

    def log(self, d):
        with self.lock, open(self.ledger, "a") as f: f.write(json.dumps(dict(time=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **d)) + "\n")
