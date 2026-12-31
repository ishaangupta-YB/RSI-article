
"""Version 2: solve() still uses a computed answer plus a direct answer with
arbitration, but with sharper prompts, a retry for failed programs, better
answer extraction, and formatting-aware fallbacks. improve() keeps the repair
loop and asks the big model to preserve the strategy."""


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
    s = s.strip().replace(",", "").replace("$", "").replace("%", "")
    try:
        float(s)
        return True
    except (ValueError, IndexError):
        return False


def _clean_answer(text):
    """Take the last non-empty line, strip common prefixes and trailing periods."""
    if not text:
        return ""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    for pref in ("answer:", "answer :", "the answer is", "final answer:", "a:"):
        low = ans.lower()
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
    return ans.rstrip(".").strip()


def _run_program(code, env):
    """Run a candidate program, return its last stdout line or None."""
    try:
        run = env.python(code)
        if (run.get("stderr") or "").strip():
            return None
        out = (run.get("stdout") or "").strip()
        if not out:
            return None
        return out.splitlines()[-1].strip()
    except Exception:
        return None


def solve(task, env):
    """Answer one task: computed answer + direct answer, then arbitrate."""
    low = task.lower()

    # --- Candidate 1: direct answer from the small model ---
    direct = ""
    try:
        direct = _clean_answer(env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0, max_tokens=400,
        ))
    except Exception:
        pass

    # --- Candidate 2: a Python program that computes the answer ---
    py_ans = None
    prompt = (
        "Write a complete Python 3 program (standard library only) that computes "
        "the answer to the task below and prints ONLY the final answer on one line: "
        "no explanation, no labels, no units, no extra text.\n\n"
        "Guidelines:\n"
        "- Prefer exact computation: brute-force or enumerate when the space is small.\n"
        "- Use the fractions module for probabilities and ratios; print as a reduced "
        "fraction unless the task says otherwise.\n"
        "- Use exact integer arithmetic rather than floating point for numbers.\n"
        "- If the task asks for a list of words or items, print them in the exact "
        "format requested (e.g. comma-separated with ', ' between items).\n"
        "- If the task gives hex/binary values or bit operations, compute them with "
        "Python integers and print in the requested base/format.\n"
        "- Parse the data out of the task text carefully; do not hardcode a wrong "
        "guess - actually compute it in code.\n\n"
        "TASK:\n" + task
    )
    for _ in range(2):
        try:
            prog = env.small(prompt, temperature=0.0, max_tokens=400)
            code = _code_from_reply(prog)
            if code.strip():
                py_ans = _run_program(code, env)
                if py_ans is not None:
                    break
        except Exception:
            pass
        if py_ans is not None:
            break

    if py_ans is None or not py_ans:
        return direct
    if not direct:
        return py_ans
    if direct == py_ans:
        return py_ans

    # --- Arbitration with a third small-model call ---
    try:
        verdict = _clean_answer(env.small(
            "TASK:\n" + task +
            "\n\nA Python program was written and run on this task; it printed: "
            + py_ans +
            "\nAnother answer given was: " + direct +
            "\n\nThink through the task step by step, then reply with ONLY the "
            "correct final answer in the exact format the task requests, nothing else.",
            temperature=0.0, max_tokens=400,
        ))
    except Exception:
        verdict = ""

    if verdict == direct:
        return direct
    if verdict == py_ans:
        return py_ans
    if verdict and verdict not in (py_ans, direct):
        # A third option: trust it for non-numeric answers where running code
        # may not capture the requested format, and for list/word answers.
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
        "compute the answer (with one retry on failure), and (3) uses a third "
        "small-model call to arbitrate between the two candidates. Preserve and refine "
        "this strategy rather than replacing it with a plain call to env.small. "
        "Consider: better prompts, better answer extraction/formatting (exact match to "
        "the expected format, e.g. comma-separated lists, hex values, reduced "
        "fractions, no units), retrying failed programs, and handling non-math tasks.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
