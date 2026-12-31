
"""Version 2: Force explicit algorithms, verify with a second pass, retry on failure."""

FENCE = "`" * 3


def _clean_code(reply):
    """Extract runnable Python from a model reply. Return best candidate or ''."""
    candidates = []
    # fenced blocks
    for m in __import__("re").finditer(FENCE + r"(?:python)?\s*\n(.*?)" + FENCE, reply, __import__("re").DOTALL):
        candidates.append(m.group(1))
    # whole reply if it looks like code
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


def solve(task, env):
    global env_global
    env_global = env

    prompt = (
        "You write Python. Given a task, write a short program using ONLY the standard library "
        "that PRINTS exactly the final answer and nothing else (no explanation, no labels, no units).\n"
        "Rules:\n"
        "- Do ALL computation in code. Never hard-code the answer or guess it.\n"
        "- Use explicit, correct algorithms (e.g. int(x, base) / int(n, base) for base conversion; "
        "count positions for the alternating-binary swap problem).\n"
        "- If the task asks for a list, format it exactly as requested (e.g. 'a, b, c' with ', ' separators).\n"
        "- For word problems, model every number and operation step by step in code.\n"
        "- Print ONLY the answer.\n\n"
        "Task:\n" + task + "\n\n"
        "Respond with ONLY the Python code in one ```python block."
    )
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = _clean_code(reply)
        if code:
            out, err = _run(code)
            if out is not None and out != "":
                return out
    except Exception:
        pass

    # Second attempt: stronger, self-checking prompt
    prompt2 = (
        "Write Python (stdlib only) that solves the task and prints ONLY the final answer.\n"
        "Before printing, add a quick self-check: compute the answer two different ways if feasible, "
        "and assert they match; if they disagree, print the careful one.\n"
        "Be extremely careful with arithmetic and with exact output formatting.\n\n"
        "Task:\n" + task + "\n\n"
        "Respond with ONLY the Python code in one ```python block."
    )
    try:
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        code2 = _clean_code(reply2)
        if code2:
            out2, _ = _run(code2)
            if out2 is not None and out2 != "":
                return out2
    except Exception:
        pass

    # Fallback: direct answer
    try:
        ans = env.small(task + "\n\nReply with ONLY the final answer, no explanation.", temperature=0.0, max_tokens=80)
        return ans.strip()
    except Exception:
        return ""


def extract(reply):
    """Find the next version's file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    blocks = []
    for p in parts:
        blocks.append(p.split(FENCE, 1)[0])
    if not blocks:
        parts = reply.split(FENCE)[1:]
        for p in parts:
            blocks.append(p.split(FENCE, 1)[0])
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    if blocks:
        return blocks[0]
    return reply


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so solve() gets more tasks right.\n"
        "The next version will be tested on unseen task types, so improve the GENERAL method, not just these cases.\n"
        "Keep both functions and their arguments. Use env.small to write Python that computes answers; "
        "the small model is bad at mental arithmetic and spelling, so force it to do all work in code with explicit algorithms.\n\n"
        + env.doc + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
