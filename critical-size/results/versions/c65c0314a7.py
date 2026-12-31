
"""Version 2: multi-attempt code generation with validation, retries, and trial-based improvement."""

FENCE = "`" * 3


def extract(source):
    """Extract the full file (with solve and improve) from a big-model reply."""
    if FENCE not in source:
        # try whole reply
        try:
            compile(source, "agent.py", "exec")
            if "def solve" in source:
                return source
        except (SyntaxError, ValueError):
            pass
        return source
    parts = source.split(FENCE)
    cands = []
    for i in range(1, len(parts), 2):
        block = parts[i]
        nl = block.find("\n")
        if nl != -1 and block[:nl].strip().lower() in ("python", "py", "python3"):
            block = block[nl + 1:]
        cands.append(block)
    # prefer a block that compiles and has solve+improve
    for b in cands:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except (SyntaxError, ValueError):
            continue
    for b in cands:
        try:
            compile(b, "agent.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return cands[0] if cands else source


def extract_code_blocks(reply):
    """Return all syntactically valid Python code blocks from a small-model reply."""
    blocks = []
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            block = parts[i]
            nl = block.find("\n")
            if nl != -1 and block[:nl].strip().lower() in ("python", "py", "python3"):
                block = block[nl + 1:]
            blocks.append(block)
    else:
        blocks.append(reply)
    out = []
    for b in blocks:
        try:
            compile(b, "prog.py", "exec")
            out.append(b)
        except (SyntaxError, ValueError):
            continue
    if not out:
        # heuristic slice
        lines = reply.splitlines()
        start = None
        for i, ln in enumerate(lines):
            s = ln.strip()
            if s.startswith(("import ", "from ", "def ", "print(", "#")):
                start = i
                break
        if start is not None:
            cand = "\n".join(lines[start:])
            try:
                compile(cand, "prog.py", "exec")
                out.append(cand)
            except (SyntaxError, ValueError):
                pass
    return out


def _looks_suspicious(answer, task):
    """Heuristic: detect answers that are clearly wrong echoes of the input."""
    if not answer:
        return True
    a = answer.strip()
    t = task.strip()
    # answer is a verbatim substring of the task and short -> likely echo
    if len(a) <= 12 and a in t and not a.replace(".", "").replace("-", "").isdigit():
        return True
    return False


def solve(task, env):
    """Answer one task by having the small model write, run, and validate a program."""
    base_prompt = (
        "Write a short Python 3 program that solves the problem below and prints ONLY the final answer "
        "(no explanations, no extra text). Use only the standard library. The program must run in under 4 seconds.\n"
        "IMPORTANT:\n"
        "- Let Python do ALL arithmetic and computation. Never compute by hand.\n"
        "- Read the problem carefully; watch for phrases like 'N times the amount' (multiply by N).\n"
        "- Print the answer with print() and nothing else.\n"
        "- For probability questions, print a reduced fraction like '1/60'.\n"
        "- For base conversion, implement the conversion; do not just echo the input.\n\n"
        "PROBLEM:\n" + task + "\n\n"
        "Reply with only the Python program in one " + FENCE + "python code block."
    )
    retry_prompt = (
        base_prompt
        + "\n\nYour previous program failed, printed nothing, or printed a suspicious answer. "
        "Write a correct, complete program that computes the answer with Python."
    )
    direct_prompt = (
        "Solve the problem below carefully. Think step by step, then reply with ONLY the final answer "
        "(no explanation, no units unless asked).\n\nPROBLEM:\n" + task
    )

    best = None
    suspicious = None
    for attempt in range(3):
        prompt = base_prompt if attempt == 0 else retry_prompt
        try:
            reply = env.small(prompt, temperature=0.0, max_tokens=350)
        except Exception:
            continue
        blocks = extract_code_blocks(reply)
        for code in blocks:
            try:
                out = env.python(code)
            except Exception:
                continue
            stdout = (out.get("stdout") or "").strip()
            stderr = (out.get("stderr") or "").strip()
            if not stdout:
                continue
            if stderr:
                # keep as fallback but keep trying
                if suspicious is None:
                    suspicious = stdout
                continue
            if _looks_suspicious(stdout, task):
                if suspicious is None:
                    suspicious = stdout
                continue
            return stdout
    if suspicious:
        return suspicious
    # fallback: ask the small model directly for the answer
    try:
        ans = env.small(direct_prompt, temperature=0.0, max_tokens=200).strip()
        if ans:
            return ans
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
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
        + "\n\nAnalyze the failure patterns and improve the general method (better prompting, validation, retries, fallbacks). "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        candidate = extract(env.big(prompt))
    except Exception:
        return source
    # validate candidate compiles and has required functions
    try:
        compile(candidate, "agent.py", "exec")
        if "def solve" not in candidate or "def improve" not in candidate:
            return source
    except (SyntaxError, ValueError):
        return source
    # try to trial the candidate; if it improves, keep it
    try:
        trial_report = env.trial(candidate)
        if trial_report.get("score", 0) >= report.get("score", 0):
            return candidate
        return source
    except Exception:
        return candidate
