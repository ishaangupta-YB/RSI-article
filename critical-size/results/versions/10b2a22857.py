
"""Version 1: uses small model to write and run Python programs for solving tasks."""

FENCE = "`" * 3
import re


def extract_code(reply):
    """Extract a Python code block from a reply, or return the whole reply."""
    m = re.search(r'```(?:python)?\s*\n(.*?)```', reply, re.S)
    if m:
        return m.group(1)
    return reply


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


def run_program(task, env, temperature=0.0, variant=0):
    """Ask the small model for a Python program, run it, and return its last output line."""
    if variant == 0:
        prompt = (
            "Write a short Python program that solves the following task. "
            "The program must compute the answer and print ONLY the final answer (no extra text). "
            "Use standard library only. Keep it under 30 lines. "
            "Put the code in a ```python code block.\n\nTASK:\n" + task
        )
    else:
        prompt = (
            "Write a Python program to solve this task. Be careful with arithmetic, base conversion, "
            "and counting. If it is a logic puzzle, encode the relationships and count carefully. "
            "Print only the final answer. Use a ```python code block.\n\nTASK:\n" + task
        )
    reply = env.small(prompt, temperature=temperature, max_tokens=400)
    code = extract_code(reply)
    if not code.strip():
        return None
    res = env.python(code)
    out = res.get("stdout", "").strip()
    if out:
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        if lines:
            return lines[-1]
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First program synthesis attempt
    ans1 = run_program(task, env, temperature=0.0, variant=0)
    if ans1 is not None:
        # Second attempt for verification
        ans2 = run_program(task, env, temperature=0.3, variant=1)
        if ans2 is not None and ans2 == ans1:
            return ans1
        if ans2 is not None and ans2 != ans1:
            # Ask small to decide between the two
            prompt = (
                "Solve the following task. Two previous attempts gave these answers: "
                + ans1 + " and " + ans2 + ". "
                "Think carefully and give the correct final answer on the last line by itself.\n\nTASK:\n" + task
            )
            reply = env.small(prompt, max_tokens=400)
            lines = [l.strip() for l in reply.splitlines() if l.strip()]
            if lines:
                return lines[-1]
            return ans1
        return ans1

    # If first failed, try second variant
    ans2 = run_program(task, env, temperature=0.5, variant=1)
    if ans2 is not None:
        return ans2

    # Fallback: direct reasoning
    prompt = (
        "Solve the following task. Think step by step, then output the final answer on the last line by itself.\n\nTASK:\n" + task
    )
    reply = env.small(prompt, max_tokens=400)
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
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
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    candidate = extract(env.big(prompt))
    try:
        compile(candidate, "agent.py", "exec")
        return candidate
    except Exception:
        return source
