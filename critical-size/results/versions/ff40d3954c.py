
"""Version 2: solve() uses the interpreter for anything with numbers, and the
small model directly for pure word/reasoning tasks. Program failures now feed
the error back for a fix instead of a blind retry. Common-world facts (animal
legs etc.) are hinted so the generated program hardcodes them instead of
guessing. Output is cleaned (no units/quotes/trailing .0). improve() now
trials candidate versions and keeps the best."""


ANIMAL_FACTS = (
    "If the task depends on common-world facts, hardcode them as a dictionary "
    "rather than guessing. Known facts include leg counts: jellyfish 0, snake 0, "
    "fish 0, worm 0; chicken/bird 2; cat, dog, lion, tiger, deer, giraffe, cow, "
    "horse, pig, elephant, bear, sheep, goat, mouse, rabbit 4; grasshopper, ant, "
    "bee, beetle, butterfly and all insects 6; spider 8; shrimp 10, crab 10, "
    "lobster 10. Months have 30/31/28 days as usual; a dozen is 12."
)


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    fence = "`" * 3
    parts = reply.split(fence + "python")[1:]
    if not parts:
        parts = reply.split(fence)[1:]
        if not parts:
            raise ValueError("no file in the reply")
    blocks = [(fence + "python").join(parts).rsplit(fence, 1)[0]] + [
        p.split(fence, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a runnable Python program out of a model reply."""
    fence = "`" * 3
    if fence in reply:
        parts = reply.split(fence)
        for i in range(1, len(parts), 2):
            b = parts[i]
            if b.startswith("python"):
                b = b[len("python"):]
            b = b.strip("\n").strip()
            try:
                compile(b, "prog.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    r = reply.strip()
    if r.startswith(fence):
        r = r.lstrip("`")
        if r.startswith("python"):
            r = r[len("python"):]
        r = r.rsplit(fence, 1)[0]
    # Maybe the model just wrote bare code with no fences.
    try:
        compile(r, "prog.py", "exec")
        return r
    except (SyntaxError, ValueError):
        return None


def _clean(ans):
    """Tidy a final answer: strip quotes, trailing periods/units-free floats."""
    a = ans.strip().strip().strip('"').strip("'").strip()
    if a.endswith(".0"):
        a = a[:-2]
    return a.strip()


def run_program(task, env, extra="", err=""):
    """Ask the small model for a program, run it, return printed answer or None."""
    prompt = (
        "Write a short Python 3 program (standard library only, no input(), "
        "no files, no randomness unless the task demands it) that solves this "
        "task and prints ONLY the final answer on one line - no explanation, "
        "no labels, no code fences.\n\nTASK:\n" + task + "\n\n"
        "Compute the answer in code (do the arithmetic, counting, searching or "
        "simulation in Python, do not do math in your head). If the task asks "
        "for a specific format (hex like 0x1F, reduced fraction like 3/4, a "
        "plain number, a word), print the answer in exactly that format. "
        "Print plain numbers: no units, no commas, no trailing .0 for integers. "
        "If the answer is a count/total, print it as an int.\n"
        + ANIMAL_FACTS + "\n" + extra + err
    )
    code = extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    if not code:
        return None, "the model did not return runnable code"
    try:
        r = env.python(code)
    except Exception as e:
        return None, "the program crashed: " + str(e)
    out = (r.get("stdout") or "").strip()
    if out:
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        if lines:
            return _clean(lines[-1]), ""
    return None, "the program printed nothing" + (
        " (stderr: " + (r.get("stderr") or "").strip()[:200] + ")"
        if (r.get("stderr") or "").strip() else ""
    )


def direct_answer(task, env):
    """Ask the small model to reason briefly and give a final answer line."""
    reply = env.small(
        task + "\n\nThink step by step briefly, then give the final answer on "
        "the last line in the form ANSWER: <answer>. The answer should match "
        "the requested format exactly (one word, a number without units, etc.).",
        temperature=0.0, max_tokens=400,
    )
    if "ANSWER:" in reply:
        return _clean(reply.rsplit("ANSWER:", 1)[1].splitlines()[0])
    lines = [ln.strip() for ln in reply.strip().splitlines() if ln.strip()]
    return _clean(lines[-1]) if lines else None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    calls = 0
    numeric = any(c.isdigit() for c in task)
    if not numeric:
        # Pure word task (family relations, riddles, etc.): the small model
        # answering directly beats code generation.
        try:
            d = direct_answer(task, env)
        except Exception:
            d = None
        calls = 1
        if d:
            return d
    # Program attempt, then one fix attempt with the error fed back.
    err = ""
    for i in range(2):
        if calls >= 3:
            break
        ans, e = run_program(
            task, env,
            extra=("NOTE: a previous attempt failed. Fix the logic, check the "
                   "required output format, and make sure the program always "
                   "prints exactly one final answer line. ") if i else "",
            err=("The previous program failed: " + err +
                 ". Find and fix the bug.") if err and i else "",
        )
        calls += 1
        if ans is not None:
            return ans
        err = e
    # Fallback: ask the small model directly with whatever calls remain.
    if calls < 3:
        try:
            d = direct_answer(task, env)
        except Exception:
            d = None
        if d:
            return d
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: "
        + str(r["got"]) + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
        for r in wrong
    )
    history = report.get("history") or []
    hist = "\n".join(
        "attempt " + str(i) + ": score " + str(h.get("score"))
        + (", accepted" if h.get("accepted") else "")
        for i, h in enumerate(history)
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "Keep the strength: never trust the small model's mental arithmetic - have it "
        "write a program and run it with env.python. Fix whatever made the tasks below "
        "fail: wrong output format, program errors, bad code extraction, or tasks that "
        "need a different strategy.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Limits per task: at most 3 env.small calls "
        "(400 tokens each), at most 6 env.python runs.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n"
        + ("\nPREVIOUS ATTEMPTS:\n" + hist + "\n" if hist else "")
        + "\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + "`" * 3 + "python code block."
    )
    best = extract(env.big(prompt))
    best_score = None
    try:
        rep = env.trial(best)
        best_score = rep["score"]
    except Exception:
        return best
    for _ in range(2):
        if best_score is not None and best_score >= report["score"]:
            break
        prompt2 = (
            "The version you wrote scored " + str(best_score) + " (the current one "
            "scores " + str(report["score"]) + "). Improve it further, especially on "
            "these failures:\n" + cases + "\n\nReply with the complete new file in one "
            + "`" * 3 + "python code block.\n\n" + env.doc
        )
        cand = extract(env.big(prompt2))
        try:
            rep2 = env.trial(cand)
            if best_score is None or rep2["score"] > best_score:
                best, best_score = cand, rep2["score"]
        except Exception:
            continue
        if best_score >= report["score"]:
            break
    return best
