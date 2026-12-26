import numpy as np, pytest
from tabletop.core import world, make_tasks, per_task, f_task, SEALED, TRAIN
from tabletop import loop, assay, inventor
from tabletop.opt_v0 import SOURCE

W = world(0.03)
U0 = np.zeros(W["D"])


def test_every_family_has_its_minimum_at_the_shift():
    for fam in TRAIN + SEALED:
        k, n, R, s, c, z = make_tasks(20, fam, fams=(fam,))
        for i in range(20):
            assert abs(f_task(k[i], n[i], R[i], s[i], c[i], s[i])) < 1e-9
            assert f_task(k[i], n[i], R[i], s[i], c[i], s[i] + 0.3) > 1e-9


def test_same_seed_same_answer_different_seed_different_answer():
    a, _ = loop.step(W, U0, U0, 40, 7); b, _ = loop.step(W, U0, U0, 40, 7); c, _ = loop.step(W, U0, U0, 40, 8)
    assert np.array_equal(a, b) and not np.array_equal(a, c)


def test_best_so_far_never_gets_worse_without_noise():
    k, n, R, s, c, z = make_tasks(30, 3, noise_frac=0.0)
    assert (np.diff(W["curves"](U0, k, n, R, s, c, z, 400, 1), axis=1) <= 1e-12).all()


def test_gate_rejects_no_change_and_mostly_rejects_equals():
    assert not loop.gate(W, U0, U0, 1)
    r = np.random.default_rng(0)
    acc = np.mean([loop.gate(W, U0 + 1e-9 * r.normal(size=U0.size), U0, i) for i in range(60)])
    assert acc <= 0.15          # nominal 5 percent false accepts, binomial slack


def test_gate_accepts_a_real_gain():
    path, _ = loop.step(W, U0, U0, 400, 11)
    assert loop.gate(W, path[-1], U0, 5)


def test_arms_spend_the_same_compute_and_share_the_first_step():
    a = loop.lineage(0.03, "recursive", 1, gens=2); b = loop.lineage(0.03, "frozen", 1, gens=2)
    assert a["p"][:2] == b["p"][:2]      # generation 1 is identical: both improvers are still u0


def test_transplant_diagonal_uses_its_own_genome_and_columns_share_tasks():
    path, _ = loop.step(W, U0, U0, 160, 3)
    t = loop.transplant(0.03, 0, [U0.tolist(), path[-1].tolist()])
    assert len(t["cells"]) == 4 * len(loop.KS) and t["p"][1] > t["p"][0]


def test_validator_blocks_escape_routes():
    ok = SOURCE
    assert inventor.validate(ok) is None
    for bad in ("import os", "x = open('f')", "x = np.load('f')", "x = ().__class__", "exec('1')",
                "np.random.seed(0)", "class Q: pass"):
        assert inventor.validate(ok + "\n" + bad) is not None


def test_paid_models_are_refused():
    with pytest.raises(AssertionError):
        inventor.call("openai/gpt-paid", "x", "t")
