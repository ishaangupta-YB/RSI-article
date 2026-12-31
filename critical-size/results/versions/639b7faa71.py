
"""Version 3: Better prompt engineering, handle relationship tasks, list reversal,
graph problems, and binary swap problems with explicit algorithm guidance."""

FENCE = "`" * 3


def _clean_code(reply):
    """Extract runnable Python from a model reply. Return best candidate or ''."""
    candidates = []
    for m in __import__("re").finditer(FENCE + r"(?:python)?\s*\n(.*?)" + FENCE, reply, __import__("re").DOTALL):
        candidates.append(m.group(1))
    if "print(" in reply:
        candidates.append(reply)
    best = ""
    for c in candidates:
        c = c.strip()
        if not c:
            continue
        try:
            compile(c, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "print(" in c:
            return c
        best = c
    return best


def _run(code):
    try:
        r = env_global.python(code)
    except Exception:
        return None, ""
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "")
    if err and "Traceback" in err:
        return None, err
    return out, err


def _detect_task_type(task):
    """Return a hint string for the prompt based on task keywords."""
    t = task.lower()
    if any(w in t for w in ["reverse", "reverses"]):
        return "This is a list/string reversal task. Parse the list carefully, reverse the order, and format exactly as requested."
    if any(w in t for w in ["relationship", "to o", "to s", "to a"]):
        return "This is a family relationship task. Build a graph of relationships from the text, then determine the relationship of the first person to the second. Answer with just the relationship word (e.g. wife, husband, mother, father, son, daughter, brother, sister, etc.)."
    if "female friends" in t or "male friends" in t or "friends with each other" in t:
        return "This is a graph/combinatorics problem. Model the social graph carefully. Count all people of the specified gender who are friends with the target person, including the target's spouse if applicable."
    if "binary string" in t and "alternating" in t:
        return "This is a minimum swaps to make binary string alternating problem. First check if it's possible (count of 0s and 1s must differ by at most 1). If impossible, print -1. Otherwise, compute min swaps to match '0101...' or '1010...' pattern."
    if "swap" in t and "alternating" in t:
        return "This is a minimum swaps to make binary string alternating problem. First check if it's possible (count of 0s and 1s must differ by at most 1). If impossible, print -1. Otherwise, compute min swaps to match '0101...' or '1010...' pattern."
    return ""


def solve(task, env):
    global env_global
    env_global = env

    hint = _detect_task_type(task)
    hint_line = ("IMPORTANT HINT: " + hint + "\n") if hint else ""

    prompt = (
        "You write Python. Given a task, write a short program using ONLY the standard library "
        "that PRINTS exactly the final answer and nothing else (no explanation, no labels, no units).\n"
        "Rules:\n"
        "- Do ALL computation in code. Never hard-code the answer or guess it.\n"
        "- Use explicit, correct algorithms.\n"
        "- If the task asks for a list, format it exactly as requested.\n"
        "- For word problems, model every number and operation step by step in code.\n"
        "- Print ONLY the answer.\n"
        + hint_line +
        "\nTask:\n" + task + "\n\n"
        "Respond with ONLY the Python code in one 