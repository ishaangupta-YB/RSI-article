
"""Version 1: adds self-checking, verification via python, and better prompting."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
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
    """Run python code, return stdout or None on failure (respecting run limits)."""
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


def _looks_numeric(s):
    s = s.strip()
    return bool(s) and (s.replace(".", "", 1).replace("-", "", 1).isdigit() or s.lstrip("-").isdigit())


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: ask the small model for a short python program that computes the
    # answer, run it, and use its output. Fall back to direct answer, then to a
    # second opinion. Only up to 3 small calls.
    prompt = (
        "You are solving a task. Write a short Python program that reads nothing "
        "from stdin, computes the answer, and prints ONLY the final answer string.\n\n"
        "TASK:\n" + task + "\n\n"
        "Rules: print the answer exactly as required (single word, number, comma-separated list, etc.). "
        "No input(). No extra text. Use only the standard library.\n\n"
        "Reply with ONLY the python code in a ```python block."
    )
    code_reply = env.small(prompt, max_tokens=400)
    code = None
    try:
        code = extract(code_reply)
        # ensure it compiles
        compile(code, "x.py", "exec")
    except Exception:
        code = None

    if code:
        out = _try_exec(env, code)
        if out is not None:
            ans = out.strip()
            if ans:
                # If the answer looks numeric, sanity-check by asking small model to confirm?
                # Instead, if numeric, just return it (fast path).
                return ans

    # Fallback 1: direct answer
    direct = env.small(task + "\n\nReply with ONLY the final answer, nothing else.")
    direct = direct.strip()
    # Strip common prefixes
    for prefix in ("answer:", "final answer:", "the answer is", "answer is"):
        if direct.lower().startswith(prefix):
            direct = direct[len(prefix):].strip()
    if direct:
        return direct

    # Fallback 2: second opinion
    return env.small(task + "\n\nThink step by step briefly, then reply with ONLY the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze the failures: many are because the weak model does bad mental arithmetic "
          "or ignores the required output format. A strong general strategy: have solve() ask the "
          "small model to write a short Python program that computes the answer, run it with env.python, "
          "and use its stdout as the answer. Fall back to direct answering if that fails. "
          "Be careful with run limits (max 6 python runs per task) and small-model call limits (max 3). "
          "Also handle output-format instructions (comma-separated lists, single word, numbers).\n\n"
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
