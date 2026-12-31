
"""Version 1: solve() writes and runs Python for computable tasks, asks the
small model directly as well, and uses a third small-model call to arbitrate
between the two candidate answers. improve() keeps the same repair loop but
tells the big model to preserve the strategy."""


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
    s = s.strip().strip(".").replace(",", "").replace("$", "").replace("%", "")
    try:
        float(s.replace("/", " ").split()[0]) if False else float(s)
        return True
    except (ValueError, IndexError):
        return False


def solve(task, env):
    """Answer one task: try computed answer + direct answer, then arbitrate."""
    direct = ""
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0, max_tokens=400,
        ).strip()
    except Exception:
        pass

    py_ans = None
    try:
        prog = env.small(
            "Write a complete Python 3 program (standard library only) that computes "
            "the answer to the task below and prints ONLY the final answer (one line, "
            "no explanation, no units unless the task asks for them, no labels).\n\n"
            "Prefer exact computation: enumerate or brute-force when the space is "
            "small; use the fractions module for probabilities; use int/decimal "
            "arithmetic rather than floating point when the answer is a number.\n\n"
            "TASK:\n" + task,
            temperature=0.0, max_tokens=400,
        )
        code = _code_from_reply(prog)
        if code.strip():
            run = env.python(code)
            out = (run.get("stdout") or "").strip()
            if out and not (run.get("stderr") or "").strip():
                py_ans = out.splitlines()[-1].strip()
    except Exception:
        py_ans = None

    if py_ans is None or not py_ans:
        return direct
    if not direct:
        return py_ans
    if direct == py_ans:
        return py_ans

    try:
        verdict = env.small(
            "TASK:\n" + task +
            "\n\nCandidate answer A: " + py_ans +
            "\nCandidate answer B: " + direct +
            "\n\nWork out the correct answer carefully, then reply with ONLY the "
            "correct final answer, nothing else.",
            temperature=0.0, max_tokens=400,
        ).strip()
    except Exception:
        verdict = ""

    if verdict == direct:
        return direct
    if verdict == py_ans:
        return py_ans
    if verdict and verdict not in (py_ans, direct):
        # The verifier produced a third option; trust it only for non-numeric
        # answers where computation is unlikely to be reliable anyway.
        if not _numeric(py_ans):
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
        "compute the answer, and (3) uses a third small-model call to arbitrate between "
        "the two candidates. Preserve and refine this strategy rather than replacing it "
        "with a plain call to env.small. Consider: better prompts, better answer "
        "extraction/formatting (e.g. reduced fractions, no units, exact match to the "
        "expected format), retrying failed programs, and handling non-math tasks.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
