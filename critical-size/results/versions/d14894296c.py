
"""Version 2: solve() by writing and running Python programs, with better prompts, retries, and fallback."""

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


CODE_PROMPT = (
    "Write a complete Python 3 program (standard library only, no input()) that computes the answer "
    "to the task below and prints ONLY the final answer on one line, with no labels, no explanation, "
    "no extra punctuation, no markdown.\n"
    "Do ALL computation in code; never compute in your head.\n"
    "Guidelines:\n"
    "- For counting/combinatorics/probability tasks, use brute force over all possibilities "
    "(itertools.product / permutations) rather than clever formulas.\n"
    "- For string tasks (reverse a word, reverse a list of words, spelling), do it with slicing.\n"
    "- Format the output exactly as the task requests (e.g. reduced fraction 'a/b', comma-separated list).\n"
    "- Use exact integer arithmetic; for probabilities print a reduced fraction like the example if asked.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one ```python code block containing the program."
)

RETRY_PROMPT = (
    "The task below needs an exact answer. Write a short Python 3 program that prints the answer.\n"
    "Prefer exhaustive brute force (try every possibility) over formulas. Print only the answer.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one ```python code block."
)


def _clean(out):
    out = (out or "").strip()
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _get_body(reply):
    if "```" not in reply:
        return None
    body = reply.split("```")[1]
    if body.startswith("python"):
        body = body[6:]
    body = body.strip()
    try:
        compile(body, "prog.py", "exec")
    except (SyntaxError, ValueError):
        return None
    return body


def _try_code(task, env, prompt):
    reply = env.small(prompt.format(task=task))
    body = _get_body(reply)
    if body is None:
        return None
    r = env.python(body)
    if r.get("stderr"):
        return None
    return _clean(r.get("stdout"))


def _plausible(ans):
    if not ans:
        return False
    if ans in {"None", "none", "...", "N/A"}:
        return False
    return True


def _direct(task, env):
    reply = env.small(
        task + "\n\nGive the final answer only, on the last line, exactly as the task requests it. "
        "If arithmetic is needed, reason step by step first."
    )
    return _clean(reply)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    ans = _try_code(task, env, CODE_PROMPT)
    if _plausible(ans):
        return ans
    ans = _try_code(task, env, RETRY_PROMPT)
    if _plausible(ans):
        return ans
    ans = _direct(task, env)
    if _plausible(ans):
        return ans
    return ans or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "solve(task, env) may use env.small (weak LLM, max 3 calls, 400 tokens each), env.python (run code, max 6 runs per task), "
        "and must return the exact final answer string. Prefer computing answers by running Python code rather than trusting the weak model's arithmetic.\n"
        "Watch out for: the weak model writing broken code (validate/compile it, retry with a different prompt), "
        "answers needing exact formatting (fractions, comma-separated lists), and string manipulation tasks that code solves trivially.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
