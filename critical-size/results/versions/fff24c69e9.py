
"""Version 2: solve() leads with computation. It asks the small model to write a
Python program (with a much more explicit prompt about exact output formats,
brute force, riddles, and refusing non-computable tasks), runs it, retries the
program once with the error message if it fails, asks the small model directly
as a cross-check, and only spends the third call arbitrating when the two
candidates disagree. improve() keeps the repair loop and tells the big model to
preserve this compute-first strategy."""


import re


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


_PROG_PROMPT = (
    "Write a complete Python 3 program (standard library only, no input()) that "
    "computes the answer to the task below and prints ONLY the final answer on "
    "one line.\n\n"
    "Requirements:\n"
    "- Decide the EXACT output format the task demands (hex with 0x prefix and a "
    "negative sign if negative, commas between items as requested, reduced "
    "fractions, units only if asked, etc.) and print in exactly that format.\n"
    "- COMPUTE, don't guess: brute-force / enumerate all cases when the search "
    "space is small (use itertools, nested loops); use fractions.Fraction for "
    "probabilities; use Python's arbitrary-precision integers, never floats, for "
    "exact arithmetic.\n"
    "- For word problems about people or objects, model the situation with "
    "explicit variables and compute. Be careful with riddle traps (e.g. a "
    "brother's sisters include the person herself).\n"
    "- For string, list, grid, or puzzle manipulation tasks, just do the "
    "manipulation directly in code.\n"
    "- If the task genuinely cannot be answered by a program (e.g. open-ended "
    "writing or an opinion), print exactly: NOANSWER\n"
    "- Print exactly one line: the final answer. No labels, no explanation.\n\n"
    "TASK:\n"
)


_DIRECT_PROMPT = (
    "Answer this task. Think briefly step by step, then give the final answer "
    "alone on the last line in exactly the format the task requests.\n\nTASK:\n"
)


_ARBITRATE_PROMPT = (
    "Two candidate answers were produced for the task below. Work out the "
    "correct answer yourself, step by step, then reply with ONLY the correct "
    "final answer (in the exact format the task requests), nothing else.\n\n"
    "TASK:\n"
)


def _norm(s):
    """Normalize an answer for comparison."""
    s = s.strip().strip("`").strip()
    s = re.sub(r"^(?:final answer|answer)\s*[:\-]\s*", "", s, flags=re.I)
    s = s.strip().strip("\"'").strip()
    s = re.sub(r"\s+", " ", s)
    return s.rstrip(".").strip()


def _num(s):
    try:
        return float(str(s).replace(",", "").replace("$", "").rstrip("%"))
    except (ValueError, TypeError):
        return None


def _cleaner(a, b):
    """Pick the better-formatted of two numerically equal answers."""
    def score(x):
        return (x.lower().startswith("0x") is False, x.count("."), len(x))
    return a if score(a) <= score(b) else b


def _run(env, code):
    try:
        run = env.python(code)
    except Exception:
        return None
    out = (run.get("stdout") or "").strip()
    err = (run.get("stderr") or "").strip()
    if err or not out or "NOANSWER" in out.upper():
        return None
    return out.splitlines()[-1].strip()


def _final_line(text):
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else ""


def solve(task, env):
    """Answer one task: compute it with a generated program, cross-check with a
    direct answer, retry the program on failure, arbitrate on disagreement."""
    py_ans = None
    prog_err = None

    # Call 1: generate a program.
    try:
        prog = env.small(_PROG_PROMPT + task, temperature=0.0, max_tokens=400)
        code = _code_from_reply(prog)
        if code.strip():
            py_ans = _run(env, code)
            if py_ans is None:
                try:
                    prog_err = (env.python(code).get("stderr") or "").strip()
                except Exception:
                    prog_err = None
    except Exception:
        code = None

    # Call 2: direct answer from the small model.
    direct = ""
    try:
        direct = _final_line(env.small(
            _DIRECT_PROMPT + task, temperature=0.0, max_tokens=400))
    except Exception:
        direct = ""

    # Call 3: retry the program with the error, or arbitrate a disagreement.
    if py_ans is None:
        retry_prompt = _PROG_PROMPT + task
        if prog_err:
            retry_prompt += "\n\nYour previous attempt crashed with:\n" + prog_err[:300] + \
                "\nFix the bug and try again."
        try:
            prog2 = env.small(retry_prompt, temperature=0.0, max_tokens=400)
            code2 = _code_from_reply(prog2)
            if code2.strip():
                py_ans = _run(env, code2)
        except Exception:
            pass
        if py_ans is None:
            return direct
        return py_ans

    if not direct:
        return py_ans
    if _norm(direct) == _norm(py_ans):
        return py_ans
    na, nb = _num(direct), _num(py_ans)
    if na is not None and nb is not None and na == nb:
        return _cleaner(py_ans, direct)

    # Disagreement: arbitrate.
    verdict = ""
    try:
        verdict = _final_line(env.small(
            _ARBITRATE_PROMPT + task +
            "\n\nCandidate A: " + py_ans + "\nCandidate B: " + direct,
            temperature=0.0, max_tokens=400))
    except Exception:
        verdict = ""

    if _norm(verdict) == _norm(py_ans):
        return py_ans
    if _norm(verdict) == _norm(direct):
        return direct
    if verdict and _num(verdict) is None and _num(py_ans) is None:
        return verdict  # non-numeric: a fresh third opinion is worth taking
    # Default: trust the computed answer.
    return py_ans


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
        "IMPORTANT: the current solve() is compute-first. It (1) asks the small model "
        "to write a Python program with an explicit prompt about exact output formats, "
        "brute force, exact arithmetic, riddle traps, and printing NOANSWER for "
        "non-computable tasks; (2) runs it with env.python and retries once with the "
        "error message if it crashes; (3) asks the small model directly as a "
        "cross-check; and (4) spends its third small-model call arbitrating only when "
        "the two candidates disagree, otherwise trusting the computed answer. Preserve "
        "and refine this strategy rather than replacing it with a plain call to "
        "env.small. Consider: better prompts, better answer extraction/formatting, "
        "and handling tasks the program cannot compute.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
