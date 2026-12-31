
"""Version 3: solve() by writing and running Python programs, with sharper prompts, three code attempts, and formatting fixes."""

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
    "to the task below and prints ONLY the final answer on one line: no labels, no explanation, "
    "no units, no extra punctuation, no markdown.\n"
    "Do ALL computation in code; never compute anything in your head.\n"
    "Read the task very carefully and translate every stated number and condition literally into code.\n"
    "Guidelines:\n"
    "- Use EXACT arithmetic. Use integers, or fractions.Fraction for probabilities/ratios. Never use floats. "
    "If a percentage is applied, implement it as multiply by Fraction(100+p,100) or Fraction(100-p,100).\n"
    "- Print the final value with print(value). If it is a Fraction that is whole, print int(value).\n"
    "- For counting/combinatorics/probability, brute force all possibilities with itertools.product/permutations.\n"
    "- For base conversion: int(s, from_base) to parse, then repeated divmod by the target base to format "
    "(lowercase letters above 9). Never convert through floats or by hand.\n"
    "- For string tasks use slicing.\n"
    "- Match the requested output format exactly (e.g. reduced fraction 'a/b', comma-separated list).\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one ```python code block containing the program."
)

RETRY_PROMPT = (
    "The task below needs an exact answer. Write a short Python 3 program that prints the answer.\n"
    "Prefer exhaustive brute force (try every possibility) over formulas.\n"
    "Use exact arithmetic (integers or fractions.Fraction), never floats. Print only the answer, no units.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one ```python code block."
)

SLOW_PROMPT = (
    "Solve the task below by writing a Python 3 program. Before the code, write one short comment line "
    "restating in plain arithmetic exactly what must be computed (e.g. 'value = 12 * 80, then * 1.75, then * 0.70').\n"
    "Then the program computes it with exact arithmetic (fractions.Fraction if not all integers) and prints "
    "only the final answer, formatted exactly as the task requests, with no units or labels.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one ```python code block."
)


def _clean(out):
    out = (out or "").strip()
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    # A float-printed integer like "1176.0" should be "1176".
    if ans.endswith(".0") and ans[:-2].lstrip("-").isdigit():
        ans = ans[:-2]
    return ans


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
    if ans in {"None", "none", "...", "N/A", "answer"}:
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
    for prompt in (CODE_PROMPT, RETRY_PROMPT, SLOW_PROMPT):
        ans = _try_code(task, env, prompt)
        if _plausible(ans):
            return ans
    return _direct(task, env)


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
        "answers needing exact formatting (fractions, comma-separated lists), float answers that should be integers, "
        "base conversions, and multi-step percentage word problems where the weak model misreads the order of operations.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
