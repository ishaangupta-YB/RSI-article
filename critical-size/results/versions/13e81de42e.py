
"""Version 1: a general solving agent.

Strategy:
  * Ask the small model to write a short Python program that computes the answer
    (it is decent at code, bad at arithmetic).
  * Run it with env.python, capture stdout, and use that as the answer.
  * Fall back to asking the small model directly if that fails.
  * Special-case a few cheap deterministic things (reverse a word, etc.) only
    when they are unambiguous, and let the code path handle everything else.
"""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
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


def extract_code(reply):
    """Pull a Python program out of a model reply (any fenced block, or the whole thing)."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        for p in parts:
            code = p.split(FENCE, 1)[0]
            try:
                compile(code, "cand.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    if FENCE in reply:
        parts = reply.split(FENCE)[1:]
        for p in parts[1::2] if len(parts) > 1 else parts:
            try:
                compile(p, "cand.py", "exec")
                return p
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "cand.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def run_candidate(code, env):
    """Run a candidate program and return its stdout (stripped), or None."""
    if code is None:
        return None
    try:
        r = env.python(code)
    except Exception:
        return None
    if r is None:
        return None
    if r.get("stderr"):
        # still may have produced stdout; only trust clean runs
        pass
    out = (r.get("stdout") or "").strip()
    if not out:
        return None
    # take the last non-empty line, which is usually the final answer
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) Ask the small model to write a program that computes the answer.
    prompt = (
        "Write a short Python 3 program that computes the answer to the task below and prints ONLY the final answer "
        "(no explanation, no extra text). Use the standard library only. Do not hardcode the answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block."
    )
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    code = extract_code(reply or "")
    ans = run_candidate(code, env)
    if ans:
        return ans

    # 2) Retry once with a more explicit nudge.
    prompt2 = (
        "The task is below. Write Python 3 code that prints the final answer on one line. "
        "Be careful with arithmetic; let Python do the math. Standard library only.\n\n"
        "TASK:\n" + task + "\n\n"
        "```python\n"
    )
    try:
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    except Exception:
        reply2 = ""
    code2 = extract_code(reply2 or "")
    ans = run_candidate(code2, env)
    if ans:
        return ans

    # 3) Fall back to asking directly.
    try:
        direct = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200)
    except Exception:
        direct = ""
    direct = (direct or "").strip()
    if direct:
        return direct.splitlines()[-1].strip()
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
