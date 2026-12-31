
"""Version 2: solve() writes and runs a Python program instead of asking the small model for the answer."""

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


def _code_prompt(task):
    return (
        "Write a short Python 3 program that computes the answer to the task below and prints ONLY the answer "
        "(no explanation, no extra text) to stdout. Use the standard library only. Use exact integer arithmetic "
        "where possible (e.g. fractions.Fraction, math.comb) rather than floating point. If the task gives a "
        "specific input, hardcode it in the program.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only one " + FENCE + "python code block containing the program."
    )


def _run_code(reply, env):
    """Extract a python program from a reply and run it; return its stdout or None."""
    try:
        blocks = reply.split(FENCE + "python")[1:]
        if not blocks:
            blocks = reply.split(FENCE)[1:]
        if not blocks:
            return None
        code = blocks[0].split(FENCE, 1)[0]
        compile(code, "prog.py", "exec")
    except Exception:
        return None
    try:
        out = env.python(code, "")
    except Exception:
        return None
    text = (out.get("stdout") or "").strip()
    if not text:
        return None
    return text


def _clean_answer(text):
    """Strip common noise from a model answer."""
    if text is None:
        return None
    t = text.strip()
    # take first non-empty line
    for line in t.splitlines():
        line = line.strip()
        if line:
            t = line
            break
    # strip surrounding quotes/backticks
    t = t.strip("`'\"")
    return t.strip()


def _direct_prompt(task):
    return (
        "Solve the task below. Reply with ONLY the final answer, no explanation, no extra words, "
        "no code fences.\n\nTASK:\n" + task
    )


def _self_check(task, ans, env):
    """Ask the small model to verify an answer; return True/False/None."""
    prompt = (
        "TASK:\n" + task + "\n\nPROPOSED ANSWER:\n" + ans + "\n\n"
        "Is the proposed answer correct? Reply with exactly YES or NO."
    )
    try:
        r = env.small(prompt, temperature=0.0, max_tokens=10)
    except Exception:
        return None
    r = (r or "").strip().upper()
    if r.startswith("YES"):
        return True
    if r.startswith("NO"):
        return False
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    candidates = []

    # Attempt 1: ask the small model for a program, run it.
    try:
        reply = env.small(_code_prompt(task), temperature=0.0, max_tokens=400)
        ans = _run_code(reply, env)
        if ans is not None:
            candidates.append(ans)
    except Exception:
        pass

    # Attempt 2: direct answer from small model.
    try:
        direct = _clean_answer(env.small(_direct_prompt(task), temperature=0.0, max_tokens=250))
        if direct:
            candidates.append(direct)
    except Exception:
        pass

    # Attempt 3: another program attempt with a nudge.
    try:
        reply2 = env.small(
            _code_prompt(task) + "\nMake sure the program prints exactly one line: the final answer.",
            temperature=0.0, max_tokens=400,
        )
        ans2 = _run_code(reply2, env)
        if ans2 is not None:
            candidates.append(ans2)
    except Exception:
        pass

    if not candidates:
        return ""
    if len(candidates) == 1:
        return candidates[0]

    # Deduplicate preserving order
    seen = set()
    uniq = []
    for c in candidates:
        k = c.strip()
        if k and k not in seen:
            seen.add(k)
            uniq.append(c)
    if len(uniq) == 1:
        return uniq[0]

    # Use self-check to pick; prefer program-derived answers (first) on ties.
    best = uniq[0]
    best_score = -1
    for c in uniq:
        v = _self_check(task, c, env)
        score = 1 if v is True else (0 if v is False else 0)
        if score > best_score:
            best_score = score
            best = c
    return best


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
