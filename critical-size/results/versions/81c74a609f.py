
"""Version 2: better prompting, output verification, multiple strategies."""

FENCE = "`" * "python".count("python") * 0 + "`" * 3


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


def _extract_format_instruction(task):
    """Detect output format requirements."""
    lower = task.lower()
    if "comma-separated" in lower:
        return "comma-separated"
    if "single word" in lower or "only the word" in lower:
        return "single word"
    if "backward" in lower:
        return "backward"
    return None


def solve(task, env):
    """Answer one task using code generation with verification."""
    fmt = _extract_format_instruction(task)

    # Strategy 1: Ask for Python code with strong instructions
    prompt = (
        "Write a Python program that solves this task and prints ONLY the final answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "CRITICAL RULES:\n"
        "- The program must actually COMPUTE the answer from the TASK, not just print a constant or echo input.\n"
        "- Print ONLY the answer, no extra text, no labels.\n"
        "- Match the required output format exactly.\n"
        "- No input(). Use only standard library.\n"
        "- If the task involves reversing, transforming, or counting, actually do the operation on the given data.\n\n"
        "Reply with ONLY the python code in a ```python block."
    )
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
            if ans:
                # Sanity check: if answer equals a number from the task, might be echoing
                # But for counting tasks, the answer could legitimately be a number from input
                # Only reject if output looks like it's just echoing the whole task
                if len(ans) < len(task) * 0.8:
                    return ans

    # Strategy 2: Direct answer with format awareness
    direct_prompt = task + "\n\n"
    if fmt == "comma-separated":
        direct_prompt += "Reply with ONLY the comma-separated list, no extra text."
    elif fmt == "single word":
        direct_prompt += "Reply with ONLY the single word answer."
    else:
        direct_prompt += "Reply with ONLY the final answer, nothing else."
    direct = env.small(direct_prompt)
    direct = _strip_prefixes(direct)
    if direct and len(direct) < 200:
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
          "output format mismatches, weak model arithmetic errors. "
          "Strategy: have solve() ask the small model for a Python program that computes the answer, "
          "run it, verify output looks reasonable, fall back to direct answer. "
          "Respect limits: max 6 python runs, max 3 small calls per task.\n\n"
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
