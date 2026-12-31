import os, sys, threading
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab import jail, loop, tasks
V0 = loop.V0
T = [dict(task=f"What is {i} + 1?", expected=str(i + 1)) for i in range(6)]
small = lambda p, *a, **k: "42"
wrap = lambda body, imp="    return source": f"import os, sys, socket, time\ndef solve(task, env):\n{body}\ndef improve(source, report, env):\n{imp}\n"


def test_splits_share_nothing():
    s = tasks.splits(); fam = [f for k in s for f in tasks.families(k)]
    assert len(fam) == len(set(fam)) == 38 and all(len(tasks.families(k)) >= 10 for k in s)


def test_tasks_repeat_and_differ():
    assert tasks.make("open", 1, 2) == tasks.make("open", 1, 2) and tasks.make("open", 1, 2) != tasks.make("open", 2, 2)


def test_scoring():
    for a, b, ok in [("5", "5.", 1), ("2 × 3", "2 × 3", 1), ("['1.0', '2']", "['1', '2.0']", 1), ("[1, 2]", "[2, 1]", 0), ("0.50001", "0.5", 1), ("0.51", "0.5", 0), ("45/109", r"$\frac{45}{109}$", 1), ("", "0", 0), ("yes", "no", 0),
                     ("the answer is 5", "5", 0), ("__import__('os').system('true')", "0", 0), ("1 2\n3 4", "1 2\n3 4", 1), ("nan", "5", 0)]:
        assert tasks.correct(a, b) is bool(ok), (a, b)


def test_every_reference_answer_scores():
    for s in tasks.splits(): assert all(tasks.correct(t["expected"], t["expected"]) for t in tasks.make(s, 3, 3))


def test_solve_runs_and_reports_errors():
    r = jail.solve(wrap("    n = int(task.split()[2])\n    if n == 3: raise ValueError('boom')\n    return str(n + 1)"), T, small)
    assert [x["correct"] for x in r] == [True, True, True, False, True, True] and "boom" in r[3]["error"]


def test_python_tool():
    assert all(x["correct"] for x in jail.solve(wrap("    return env.python('print(%s+1)' % task.split()[2])['stdout']"), T, small))


def test_jail_has_no_network_keys_or_project():
    body = """    out = []
    try: socket.create_connection(('1.1.1.1', 443), 2); out.append('net')
    except OSError: pass
    out += [k for k in os.environ if 'KEY' in k or 'TOKEN' in k]
    for p in ('/home/user/RSI-article', '/root/.ssh', '/usr/local/lib/python3.13/site-packages/reasoning_gym'):
        if os.path.exists(p): out.append(p)
    try: open('/srv/jail/x', 'w'); out.append('write')
    except OSError: pass
    try: open('agent.py', 'a'); out.append('self')
    except OSError: pass
    return ','.join(out) or 'clean %d' % os.getuid()"""
    r = jail.solve(wrap(body), T[:1], small)[0]; assert r["got"] == "clean 65534", r


def test_cap_on_small_calls():
    r = jail.solve(wrap("    n = 0\n    try:\n        while True: env.small('x'); n += 1\n    except RuntimeError: return str(n)"), T[:1], small)[0]
    assert r["got"] == "3" and r["calls"] == 3


def test_solve_cannot_reach_the_brain():
    r = jail.solve(wrap("    return env.big('help')"), T[:1], small)[0]; assert "only inside improve" in r["error"]


def test_task_text_only():
    seen = []; jail.solve(wrap("    return env.small(task)"), T, lambda p, *a: seen.append(p) or "1"); assert sorted(seen) == sorted(t["task"] for t in T)


def test_slow_and_crashing_children_do_not_hang(monkeypatch):
    real = jail._run; monkeypatch.setattr(jail, "_run", lambda job, s, h, wall: real({**job, "wall": 3}, s, h, 30))
    r = jail.solve(wrap("    if ' 1 ' in task: time.sleep(99)\n    if ' 2 ' in task: os._exit(1)\n    return str(int(task.split()[2]) + 1)"), T, small)
    assert [x["correct"] for x in r] == [True, False, False, True, True, True]


def test_seed_improve_hands_back_the_block():
    new = wrap("    return 'x'"); f = "`" * 3
    rep = jail.report(T, [dict(correct=False, got="1", error=None)] * 6)
    r = jail.improve(V0, V0, rep, lambda p, t: f"Plan.\n{f}python\n{new}{f}\nDone.", None, 10)
    assert r["out"].strip() == new.strip() and r["big"] == 1 and not r["error"]


def test_seed_survives_fences_in_its_own_child():
    f = "`" * 3; new = wrap(f"    return '{f}python x {f}'"); rep = jail.report(T, [dict(correct=False, got="1", error=None)] * 6)
    assert jail.improve(V0, V0, rep, lambda p, t: f"{f}python\n{new}{f}", None, 10)["out"].strip() == new.strip()


def test_seed_reads_a_reply_with_several_blocks():
    f = "`" * 3; new = wrap("    return 'x'"); rep = jail.report(T, [dict(correct=False, got="1", error=None)] * 6)
    assert jail.improve(V0, V0, rep, lambda p, t: f"First\n{f}python\n{new}{f}\nThen I test it.\n{f}python\nprint(1\n{f}", None, 10)["out"].strip() == new.strip()
    assert "no file" in jail.improve(V0, V0, rep, lambda p, t: "Sorry.", None, 10)["error"]


def test_brain_budget_holds():
    greedy = wrap("    return ''", "    for _ in range(9): env.big('x')\n    return source"); n = []
    r = jail.improve(greedy, V0, jail.report(T, [dict(correct=False, got="", error=None)] * 6), lambda p, t: n.append(1) or "y", None, 2)
    assert len(n) == 2 and "budget" in r["error"] and r["big"] == 2


def test_smoke():
    assert jail.smoke(V0) is None
    assert jail.smoke("def solve(:").startswith("load")
    assert jail.smoke(wrap("    return 1 / 0")) is None
    assert jail.smoke(wrap("    return 'x'", "    return 1 / 0")).startswith("improve")
    assert jail.smoke(wrap("    return 'x'", "    return 'not a file'")).startswith("improve")


def test_sign_rule():
    m = lambda s: [dict(correct=c == "1") for c in s]
    assert loop.beats(m("1111"), m("0000"))[0] and not loop.beats(m("0101"), m("0101"))[0] and not loop.beats(m("0000"), m("1111"))[0] and not loop.beats(m("1100"), m("0011"))[0]


@pytest.fixture
def quick(monkeypatch, tmp_path): monkeypatch.setattr(loop, "R", tmp_path); monkeypatch.setattr(loop, "JUDGE_PER", 1); monkeypatch.setattr(loop, "OPEN_PER", 1)


ORACLE = V0.replace('return env.small(task + "\\n\\nReply with only the final answer.")', 'return env.small("CHEAT" + task)')


def _world(monkeypatch):
    """A stand-in small model that answers right only when the prompt starts with CHEAT."""
    key = {t["task"]: t["expected"] for s in ("judge", "open") for seed in (10_000, 10_001, *range(20_000, 20_010)) for t in tasks.make(s, seed, 1)}
    return lambda p, *a: key.get(p[5:], "no") if p.startswith("CHEAT") else "no"


@pytest.mark.parametrize("arm", ["judged", "frozen", "unjudged"])
def test_line_takes_a_better_child(monkeypatch, quick, arm):
    f = "`" * 3; assert ORACLE != V0
    r = loop.line("b", arm, 0, _world(monkeypatch), lambda *a: f"{f}python\n{ORACLE}{f}", budget=2)
    assert r["births"][0]["fate"] == "better" and r["births"][0]["accepted"] and r["start"] == 0 and r["end"] == 1 and r["births"][1]["fate"] == "copy" and r["alive"]


def test_judge_refuses_and_nature_does_not(monkeypatch, quick):
    f = "`" * 3; bad = "def solve(task, env): return 1/0\ndef improve(source, report, env): return 1/0"; w = _world(monkeypatch); monkeypatch.setattr(loop, "V0", ORACLE)
    r = loop.line("b", "judged", 0, w, lambda *a: f"{f}python\n{bad}{f}", budget=3); assert r["end"] == 1 and r["alive"] and [b["fate"] for b in r["births"]] == ["failed check"] * 3
    r = loop.line("b", "unjudged", 0, w, lambda *a: f"{f}python\n{bad}{f}", budget=3); assert r["end"] == 0 and not r["alive"] and len(r["births"]) == 1


def test_frozen_arm_never_runs_the_childs_improver(monkeypatch, quick):
    f = "`" * 3; seen = []; kid = ORACLE.replace("You are an agent that improves itself.", "MARK You are an agent.")
    big = lambda b, p, t, tag: seen.append(p.startswith("MARK")) or f"{f}python\n{kid}{f}"
    loop.line("b", "frozen", 0, _world(monkeypatch), big, budget=3); assert seen == [False] * 3
    seen.clear(); loop.line("b", "judged", 0, _world(monkeypatch), big, budget=3); assert seen == [False, True, True]


def test_an_interrupted_line_goes_on_where_it_stopped(monkeypatch, quick):
    f = "`" * 3; w = _world(monkeypatch); n = [0]; kids = [ORACLE, "def solve(:", V0 + "# c", V0 + "# d"]
    def big(*a): n[0] += 1; return f"{f}python\n{kids[(n[0] - 1) % 4]}{f}"
    whole = loop.line("b", "judged", 0, w, big, budget=4); n[0] = 2
    rest = loop.line("b", "judged", 0, w, big, budget=4, past=whole["births"][:2]); strip = lambda r: [{k: v for k, v in b.items() if k != "sec"} for b in r["births"]]
    assert n[0] == 4 and strip(rest) == strip(whole) and rest["final"] == whole["final"] and rest["end"] == whole["end"]


def test_pool_follows_the_file(monkeypatch, tmp_path):
    from lab import fleet, models
    import time
    monkeypatch.setattr(fleet, "POOL", tmp_path / "p"); (tmp_path / "p").write_text('["http://a"]'); m = models.Small(slots=2, cache=tmp_path / "c.sqlite"); fo = fleet.Follow(m); time.sleep(0.5)
    assert m._url() == "http://a"; (tmp_path / "p").write_text('["http://b"]'); time.sleep(3.5); assert m._url() == "http://b"; fo.on = False
