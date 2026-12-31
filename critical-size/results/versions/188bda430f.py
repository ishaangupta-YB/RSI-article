
"""Version 1, self-improving agent."""

import re
import sys

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # try without 'python'
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _try_python_solution(task, env):
    """Ask the small model to write a Python program that solves the task, run it, return its stdout."""
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer (no extra text). "
        "Use only the standard library. The program should be self-contained.\n\n"
        + task + "\n\n"
        "Print the answer and nothing else."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    # Extract code block
    code_blocks = re.findall(FENCE + r"(?:python)?\s*\n(.*?)" + FENCE, reply, re.DOTALL)
    if code_blocks:
        code = code_blocks[0].strip()
    else:
        # Try to find any code-like content
        lines = reply.strip().split("\n")
        code_lines = []
        in_code = False
        for line in lines:
            if line.strip().startswith(FENCE):
                if in_code:
                    break
                in_code = True
                continue
            if in_code:
                code_lines.append(line)
        if code_lines:
            code = "\n".join(code_lines)
        else:
            return None

    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return stdout
    except Exception:
        pass
    return None


def _try_direct(task, env):
    """Ask the small model for the direct answer."""
    reply = env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0, max_tokens=200)
    return reply.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: First try to get a Python program from the small model, run it.
    # If that fails or returns empty, fall back to direct answer.
    # We can make up to 3 small calls and 6 python runs.

    # First attempt: ask for a Python program
    py_answer = _try_python_solution(task, env)
    if py_answer and py_answer.strip():
        return py_answer.strip()

    # Second attempt: direct answer
    direct = _try_direct(task, env)
    if direct and direct.strip():
        return direct.strip()

    # Third attempt: ask again with different phrasing
    reply = env.small(
        "Solve this task step by step, then give the final answer on the last line after 'ANSWER:'.\n\n" + task,
        temperature=0.0,
        max_tokens=350,
    )
    # Try to extract after ANSWER:
    m = re.search(r"ANSWER:\s*(.*)", reply, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    # Otherwise return the last non-empty line
    lines = [l.strip() for l in reply.strip().split("\n") if l.strip()]
    if lines:
        return lines[-1]
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "IMPORTANT STRATEGY: The small model is bad at mental arithmetic and long reasoning but decent at writing short Python programs. "
        "The best approach is to ask the small model to write a Python program that computes the answer, then run that program with env.python(). "
        "If the program approach fails, fall back to asking for a direct answer.\n"
        "Be careful with formatting: match the expected answer format exactly (e.g., reduced fractions, comma-separated lists, single words).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
