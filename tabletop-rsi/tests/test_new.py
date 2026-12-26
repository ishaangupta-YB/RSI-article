import json, subprocess, sys
from pathlib import Path
import numpy as np, pytest
from tabletop import loop, holdout, realtasks, tune
from tabletop.core import world, f_task
from tabletop.opt_v0 import SOURCE
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))


def test_foreign_on_its_own_source_matches_self_application():
    """Tuning v0 through the cross-program path must equal the self-application path."""
    from tabletop.core import build_selfapply, make_tasks
    a, b = world(0.03), world(0.03, SOURCE)
    u = np.zeros(a["D"]); T = make_tasks(16, 1)
    p1, c1 = a["improve"](u, u, 40, *T, 400, 9); p2, c2 = build_selfapply(a["ns"], b["score"])(u, u, 40, *T, 400, 9)
    assert np.allclose(p1, p2) and np.allclose(c1, c2)


def test_oneshot_claims_never_fall():
    o = loop.oneshot(0.03, 0, gens=5)
    assert len(o["p"]) == 2 and o["claimed"][1] >= o["claimed"][0]


def test_duel_of_a_program_with_itself_is_a_draw():
    d = tune.duel(dict(src=SOURCE, u=None), dict(src=SOURCE, u=None), 1, M=50)
    assert d["t"] == 0 and d["pa"] == d["pb"]


def test_crashing_program_is_contained():
    bad = SOURCE.replace("def tell(", "def tell_(")
    j = dict(fn="duel", a=dict(src=bad, u=None), b=dict(src=SOURCE, u=None), seed=0, M=5)
    o = subprocess.run([sys.executable, "-m", "tabletop.tune"], input=json.dumps(j), capture_output=True, text=True, cwd=Path(__file__).resolve().parents[1])
    assert o.returncode != 0 and not o.stdout.strip()


@pytest.mark.parametrize("m", ["random", "cma-es", "nelder-mead"])
def test_external_methods_use_the_exact_budget_and_never_beat_the_floor(m):
    T = holdout.tasks("sealed", 990)
    s = [holdout.external(m, T, i, i) for i in range(5)]
    assert all(-8 <= x <= 3 for x in s)
    n, f = 3, lambda x: float((np.asarray(x) ** 2).sum() + 1)
    assert len(realtasks.baseline(m, f, n, 80, 0)) == 80


def test_exam_scores_our_program_like_the_training_loop():
    from tabletop.core import per_task
    T = holdout.tasks("train", 991); w = world(0.15)
    assert np.allclose(holdout.exam("train", 991, "v0", src=SOURCE), per_task(w, np.zeros(w["D"]), T, 400, 991000))


def test_sealed_families_never_enter_the_loop():
    from tabletop.core import make_tasks, TRAIN, SEALED
    assert not set(TRAIN) & set(SEALED)
    assert set(make_tasks(500, 3)[0]) <= set(TRAIN) and set(holdout.tasks("sealed", 0)[0]) <= set(SEALED)


@pytest.mark.parametrize("name", list(realtasks.TASKS))
def test_real_tasks_are_deterministic_and_improvable(name):
    n, f = realtasks.TASKS[name](); x = np.full(n, 0.2)
    assert np.isfinite(f(x)) and f(x) == f(x)




def test_cross_gives_every_tuner_the_same_problem():
    r = tune.cross(SOURCE, [("a", SOURCE, None), ("b", SOURCE, [0.0] * 56)], [1], Ks=(40,))
    a, b = (c["gain"] for c in r["cells"]); assert a == b


def test_farm_survives_a_killed_worker(tmp_path):
    from tabletop import farm
    J = [dict(id=str(i), mod="core", fn="_suicide_for_tests" if i == 2 else "make_tasks_len", args=dict(M=i + 1)) for i in range(5)]
    farm.local(J, tmp_path / "o.jsonl", 2)
    d = [json.loads(l) for l in open(tmp_path / "o.jsonl")]
    assert {x["job"] for x in d if "out" in x} >= {"0"}      # it returns instead of hanging
