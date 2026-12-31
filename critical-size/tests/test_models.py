import json, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab import models


def test_turns_are_first_come_first_served():
    t = models.Turns(1); got = []
    def w(i):
        with t: got.append(i); time.sleep(0.01)
    with t:
        T = []
        for i in range(8): T.append(threading.Thread(target=w, args=(i,))); T[-1].start(); time.sleep(0.01)
    [x.join() for x in T]; assert got == list(range(8)) and t.free == 1


@pytest.fixture
def server():
    """A small stand-in for both kinds of model server."""
    box = dict(hits=0, busy=0, most=0, fail=[]); lk = threading.Lock()

    class S(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            with lk: box["hits"] += 1; box["busy"] += 1; box["most"] = max(box["most"], box["busy"]); code = box["fail"].pop(0) if box["fail"] else 200
            time.sleep(0.05); self.send_response(code); self.end_headers()
            if code == 200 and b.get("stream"):
                for w in ("he", "llo"): self.wfile.write(b"data: " + json.dumps(dict(choices=[dict(delta=dict(content=w))])).encode() + b"\n\n")
                self.wfile.write(b"data: " + json.dumps(dict(choices=[dict(delta={}, finish_reason="stop")])).encode() + b"\n\ndata: [DONE]\n\n")
            elif code == 200: self.wfile.write(json.dumps(dict(choices=[dict(message=dict(content=f"{b['seed']}"))])).encode())
            with lk: box["busy"] -= 1
    s = ThreadingHTTPServer(("127.0.0.1", 0), S); threading.Thread(target=s.serve_forever, daemon=True).start(); box["url"] = f"http://127.0.0.1:{s.server_port}"; yield box; s.shutdown()


def test_small_caches_and_repeats(server, tmp_path):
    m = models.Small([server["url"]], slots=2, cache=tmp_path / "c.sqlite"); a = m("hi"); assert m("hi") == a and server["hits"] == 1
    assert m("hi", temperature=0.7, nth=0) != m("hi", temperature=0.7, nth=1) and m("hi", temperature=0.7, nth=1) == m("hi", temperature=0.7, nth=1) and server["hits"] == 3
    R = []; T = [threading.Thread(target=lambda: R.append(m("same"))) for _ in range(9)]; [t.start() for t in T]; [t.join() for t in T]; assert len(set(R)) == 1 and server["hits"] == 4


def test_big_streams_retries_and_respects_four_places(server, tmp_path, monkeypatch):
    real = models._stream; monkeypatch.setattr(models, "_stream", lambda u, *a: real(server["url"] + "/v1/chat/completions", *a)); monkeypatch.setattr(models.time, "sleep", lambda s, z=time.sleep: z(min(s, 0.01)))
    b = models.Big(rpm=60000, ledger=tmp_path / "l"); server["fail"] = [429, 503]; assert b("x/y", "hi") == "hello"
    T = [threading.Thread(target=b, args=("x/y", "hi")) for _ in range(12)]; [t.start() for t in T]; [t.join() for t in T]; assert server["most"] <= 4
    server["fail"] = [402]
    with pytest.raises(SystemError): b("x/y", "hi")
    assert "402" in (tmp_path / "l").read_text()
