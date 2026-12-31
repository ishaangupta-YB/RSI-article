
"""Version 2: prefer Python for most tasks, better prompts, multiple attempts."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_code(reply):
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    if FENCE in reply:
        return reply.split(FENCE, 1)[1].split(FENCE, 1)[0]
    return reply


def _try_python(task, env, extra=""):
    prompt = (
        "Write a short, complete Python program that computes and prints the answer to this task.\n"
        "Only use the standard library. Print ONLY the final answer, nothing else.\n"
        "Do the full computation in code - do not hardcode or guess.\n\n"
        "TASK:\n" + task + "\n\n"
        + extra +
        "\nReply with a single " + FENCE + "python code block."
    )
    try:
        reply = env.small(prompt, max_tokens=350)
    except Exception:
        return None
    code = _extract_code(reply)
    if not code or "def solve" in code:
        return None
    try:
        res = env.python(code, "")
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    return out if out else None


def _direct_answer(task, env):
    prompt = task + "\n\nReply with only the final answer, no explanation."
    try:
        return (env.small(prompt, max_tokens=350) or "").strip()
    except Exception:
        return ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.lower()

    # Tasks that are clearly computational - use Python first
    compute_keywords = [
        "convert", "base-", "decrypt", "encrypt", "caesar", "cipher",
        "reverse", "count", "how many", "sum", "total", "calculate",
        "compute", "probability", "fraction", "gcd", "lcm", "prime",
        "binary", "hex", "modulo", "remainder", "product", "average",
        "swap", "legs", "skeins", "appear", "times does"
    ]

    # Tasks that are clearly language/creative - use direct
    lang_keywords = [
        "write a", "compose", "poem", "story", "describe", "explain",
        "what is the meaning", "define", "synonym", "antonym"
    ]

    use_python = any(k in t for k in compute_keywords)
    use_direct = any(k in t for k in lang_keywords)

    if use_direct and not use_python:
        ans = _direct_answer(task, env)
        if ans:
            return ans
        ans = _try_python(task, env)
        if ans:
            return ans
        return ""

    # Default: try Python first (more reliable for exact answers)
    ans = _try_python(task, env)
    if ans:
        return ans

    ans = _direct_answer(task, env)
    if ans:
        return ans

    ans = _try_python(task, env)
    if ans:
        return ans
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) +
        (("\nERROR: " + str(r.get("error", ""))) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
