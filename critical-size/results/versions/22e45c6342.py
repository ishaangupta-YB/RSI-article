
"""Version 2: stronger code-generation prompt (compute, don't hard-code),
better answer extraction from direct answers, retry with a second code
prompt, and answer normalisation."""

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


def _looks_computational(task):
    """Heuristic: does the task contain numbers or ask for a count/amount?"""
    words = task.lower()
    if any(ch.isdigit() for ch in task):
        return True
    keywords = ("how many", "how much", "count", "total", "number of",
                "minimum", "maximum", "sum", "calculate", "compute",
                "difference", "average", "probability", "odds", "convert",
                "swaps", "legs", "base", "fraction")
    return any(k in words for k in keywords)


def _extract_code(reply):
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    elif FENCE in reply:
        code = reply.split(FENCE, 2)[1]
    else:
        code = reply
    return code.strip()


def _clean_answer(ans):
    ans = ans.strip().strip('"').strip("'").strip()
    ans = ans.rstrip(".").strip()
    return ans


def _run_code(task, env, hint=""):
    """Ask the small model to write a program that computes the answer, run it."""
    prompt = (
        "Write a short Python 3 program (standard library only) that COMPUTES the "
        "answer to the task below and prints ONLY the final answer with one print().\n"
        "Rules:\n"
        "- The program must actually calculate the answer (enumerate, simulate, or "
        "search over all possibilities). Do NOT hard-code the final answer.\n"
        "- No input(), no explanation. Hard-code the task's data as literals.\n"
        "- If the answer is a probability or odds, print it as a reduced fraction like 3/7.\n"
        "- If the answer is a count or number, print just the number.\n"
        + (hint + "\n" if hint else "")
        + "\nTASK: " + task + "\n\n"
        "Reply with only one ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    if not code:
        return None
    try:
        result = env.python(code)
    except Exception:
        return None
    out = (result.get("stdout") or "").strip()
    if not out:
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def _direct(task, env):
    """Ask the small model to reason then state a final answer."""
    prompt = (
        "Solve this task. Think it through briefly, then give the final answer "
        "on the last line in the exact form:\n"
        "FINAL ANSWER: <answer>\n"
        "The final answer must be very short (a number, a word, or a few words).\n\n"
        "TASK: " + task
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    for line in reversed(lines):
        low = line.lower()
        if low.startswith("final answer:"):
            ans = line.split(":", 1)[1].strip()
            if ans:
                return ans
        if low.startswith("answer:"):
            ans = line.split(":", 1)[1].strip()
            if ans:
                return ans
    if lines:
        return lines[-1]
    return reply.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    answer = None
    if _looks_computational(task):
        answer = _run_code(task, env)
        if answer is None:
            answer = _direct(task, env)
        if answer is None:
            answer = _run_code(
                task,
                env,
                "Hint: brute-force every possibility with nested loops or "
                "itertools; verify small cases by hand first.",
            )
    else:
        answer = _direct(task, env)
        if not answer:
            answer = _run_code(task, env)
    if answer is None:
        answer = ""
    return _clean_answer(answer)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] +
        "\nGOT: " + str(r.get("got")) +
        ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Useful constraints: solve() may call env.small at most 3 times per task "
        "(max 400 tokens each) and env.python at most 6 times per task. "
        "A good general strategy: detect computational tasks and answer them by "
        "having the small model write a Python program that genuinely computes "
        "(enumerates/simulates) the answer, then run it with env.python; use a "
        "direct-answer prompt with a clear 'FINAL ANSWER:' marker as the fallback. "
        "Ask for probabilities as reduced fractions and make sure the last "
        "non-empty line of any direct reply is used if no FINAL ANSWER marker "
        "appears.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
