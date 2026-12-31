
"""Version 2: solve() asks the small model directly, and writes/runs Python
programs (with one retry on failure) to compute answers. A third small-model
call arbitrates disagreements. improve() refines the strategy with error
analysis."""


FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def _code_from_reply(text):
    """Pull Python source out of a model reply (fenced or bare)."""
    if FENCE + "python" in text:
        chunks = []
        rest = text
        while FENCE + "python" in rest:
            rest = rest.split(FENCE + "python", 1)[1]
            if FENCE in rest:
                chunks.append(rest.split(FENCE, 1)[0])
                rest = rest.split(FENCE, 1)[1]
            else:
                chunks.append(rest)
                break
        return "\n\n".join(c for c in chunks if c.strip())
    return text


def _numeric(s):
    s = (s or "").strip().replace(",", "").replace("$", "").replace("%", "").replace(" ", "")
    try:
        float(s)
        return True
    except (ValueError, IndexError):
        return False


def _norm(s):
    """Light normalization for comparing candidate answers."""
    s = (s or "").strip().rstrip(".").strip()
    if s.lower().endswith(".0") and _numeric(s):
        s = s[:-2]
    return s


def _try_program(task, env, hint=""):
    """Ask the small model for a program, run it, return the last stdout line."""
    prompt = (
        "Write a complete Python 3 program (standard library only) that computes "
        "the answer to the task below and prints ONLY the final answer on one line "
        "(no explanation, no labels, no extra words, no units unless the task asks "
        "for them).\n\n"
        "Guidelines:\n"
        "- Prefer exact computation: enumerate / brute-force when the space is small.\n"
        "- Use the fractions module for probabilities and exact ratios.\n"
        "- Use integer arithmetic, not floats, when the answer is a number.\n"
        "- If the task asks for a list, print it in exactly the format requested.\n"
        "- If the answer is a word or phrase, print it exactly as it should appear.\n"
        "- Print the result with print().\n"
    )
    if hint:
        prompt += "\nNote: " + hint + "\n"
    prompt += "\nTASK:\n" + task
    try:
        prog = env.small(prompt, temperature=0.0, max_tokens=400)
    except Exception:
        return None
    code = _code_from_reply(prog)
    if not code.strip():
        return None
    try:
        run = env.python(code)
    except Exception:
        return None
    out = (run.get("stdout") or "").strip()
    if out and not (run.get("stderr") or "").strip():
        return out.splitlines()[-1].strip()
    return None


def solve(task, env):
    """Answer one task: direct answer + computed answer, then arbitrate."""
    direct = ""
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else. "
            "If the task asks for reasoning, still end with just the final answer "
            "value on its own.",
            temperature=0.0, max_tokens=400,
        ).strip()
        # If the model rambled, keep the last non-empty line.
        if direct and "\n" in direct:
            lines = [l.strip() for l in direct.splitlines() if l.strip()]
            direct = lines[-1] if lines else ""
    except Exception:
        direct = ""

    py_ans = _try_program(task, env)
    if py_ans is None:
        # One retry with a different emphasis.
        py_ans = _try_program(
            task, env,
            hint="re-read the task carefully; handle edge cases; make sure the "
                 "printed value matches exactly what the task asks for "
                 "(format, units, sign, list formatting).",
        )

    if py_ans is None or not py_ans:
        return direct
    if not direct:
        return py_ans
    if _norm(direct) == _norm(py_ans):
        return py_ans

    try:
        verdict = env.small(
            "TASK:\n" + task +
            "\n\nCandidate answer A: " + py_ans +
            "\nCandidate answer B: " + direct +
            "\n\nSolve the task yourself step by step. Then reply with ONLY the "
            "correct final answer, nothing else.",
            temperature=0.0, max_tokens=400,
        ).strip()
        if verdict and "\n" in verdict:
            lines = [l.strip() for l in verdict.splitlines() if l.strip()]
            verdict = lines[-1] if lines else ""
    except Exception:
        verdict = ""

    if _norm(verdict) == _norm(direct) and verdict:
        return direct
    if _norm(verdict) == _norm(py_ans) and verdict:
        return py_ans
    if verdict and verdict not in (py_ans, direct) and not _numeric(py_ans):
        return verdict
    # Default: trust the computed answer when it looks numeric, else the direct one.
    return py_ans if _numeric(py_ans) else direct


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        "IMPORTANT: the current solve() already (1) asks the small model for a direct "
        "answer, (2) asks it to write a Python program that is run with env.python to "
        "compute the answer (with one retry on failure), and (3) uses a third "
        "small-model call to arbitrate between the two candidates. Preserve and "
        "refine this strategy rather than replacing it with a plain call to "
        "env.small. Consider: better prompts, better answer extraction/formatting "
        "(exact match to the expected format), handling word problems and list "
        "answers, and handling non-math tasks.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
