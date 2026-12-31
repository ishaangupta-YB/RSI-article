
"""Version 3: better code prompts, output verification, format handling, multiple strategies."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
            p.split(FENCE, 1)[0] for p in parts
        ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _try_exec(env, code, stdin=""):
    if not hasattr(env, "_runs"):
        env._runs = 0
    if env._runs >= 6:
        return None
    env._runs += 1
    try:
        res = env.python(code, stdin)
        return res.get("stdout", "")
    except Exception:
        return None


def _strip_prefixes(s):
    s = s.strip()
    for prefix in ("answer:", "final answer:", "the answer is", "answer is", "result:"):
        if s.lower().startswith(prefix):
            s = s[len(prefix):].strip()
    return s


def _looks_like_answer(ans, task):
    """Basic sanity checks on an answer."""
    if not ans or not ans.strip():
        return False
    ans = ans.strip()
    if len(ans) > 500:
        return False
    # Don't echo the whole task
    if len(ans) > len(task) * 0.7:
        return False
    return True


def _format_numeric(s):
    """If s is a float that's essentially an integer, return the integer form."""
    s = s.strip()
    try:
        f = float(s)
        if abs(f - round(f)) < 1e-9:
            return str(int(round(f)))
    except ValueError:
        pass
    return s


def _code_prompt(task, hint=""):
    return (
        "Write a Python program that solves this task and prints ONLY the final answer.\n\n"
        "TASK:\n" + task + "\n\n"
        + (hint + "\n\n" if hint else "")
        + "CRITICAL RULES:\n"
        "- The program must actually COMPUTE the answer from the TASK data.\n"
        "- Do NOT just print a constant or echo part of the input.\n"
        "- Print ONLY the final answer, no extra text, no labels, no explanation.\n"
        "- Match the required output format exactly (comma-separated, fraction, integer, etc.).\n"
        "- No input(). Use only standard library.\n"
        "- If the answer is a whole number, print it as an integer (no .0).\n"
        "- For probability as a reduced fraction, print like '1/6'.\n"
        "- For 'dozens', divide by 12 and if it asks for whole dozens, use integer division or round as appropriate.\n\n"
        "Reply with ONLY the python code in a ```python block."
    )


def solve(task, env):
    """Answer one task using code generation with verification, then fallbacks."""
    lower = task.lower()

    # Detect hints for common task types
    hint = ""
    if "caesar" in lower or "cipher" in lower or "rot" in lower:
        hint = ("HINT: For Caesar/ROT ciphers, try all 25 possible shifts and pick the one "
                "that produces readable English. The shift direction may be either way.")
    elif "probability" in lower or "odds" in lower or "chance" in lower:
        hint = "HINT: Compute the exact probability. If asked for a reduced fraction, output like '1/6'."
    elif "dozen" in lower:
        hint = "HINT: 'Dozens' means divide by 12. Check if the answer should be a whole number."
    elif "swap" in lower and "alternat" in lower:
        hint = ("HINT: Minimum swaps to make binary string alternating: try target patterns "
                "'0101...' and '1010...', count mismatched positions, answer is half the mismatches "
                "(must be equal counts of 0s and 1s in each target, else -1).")
    elif "married" in lower or "relationship" in lower or "what is" in lower and "to" in lower:
        hint = "HINT: Answer with the relationship word only (e.g., husband, wife, mother, son)."

    # Strategy 1: Code generation with hint
    prompt = _code_prompt(task, hint)
    code_reply = env.small(prompt, max_tokens=400)
    code = None
    try:
        code = extract(code_reply)
        compile(code, "x.py", "exec")
    except Exception:
        code = None

    if code:
        out = _try_exec(env, code)
        if out is not None:
            ans = out.strip()
            if _looks_like_answer(ans, task):
                ans = _format_numeric(ans)
                return ans

    # Strategy 2: Direct answer
    direct_prompt = task + "\n\nReply with ONLY the final answer, nothing else."
    direct = env.small(direct_prompt)
    direct = _strip_prefixes(direct)
    if direct and len(direct) < 200 and _looks_like_answer(direct, task):
        return direct

    # Strategy 3: Second opinion with reasoning
    return env.small(task + "\n\nThink step by step, then reply with ONLY the final answer.")


def improve(source, report, env):
    """Write a better version. Return complete source code."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on unseen task types, so improve the general method.\n"
        "Keep both solve() and improve() functions with their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze failures. Common issues: code doesn't actually solve the task, "
          "output format mismatches, weak model arithmetic errors, wrong algorithm. "
          "Strategy: have solve() ask the small model for a Python program that computes the answer, "
          "run it, verify output looks reasonable, fall back to direct answer. "
          "Add task-type-specific hints to improve code quality. "
          "Respect limits: max 6 python runs, max 3 small calls per task.\n\n"
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
