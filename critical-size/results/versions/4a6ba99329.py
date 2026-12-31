
"""Version 2: write Python programs with the small model, run them with env.python, verify outputs, and fall back to direct answers. Includes retries, self-checks, and cleanup."""

import re
import sys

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
    """Extract a Python code block (or the whole reply) from a small-model reply."""
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            b = parts[i]
            if b.startswith("python"):
                b = b[6:]
            try:
                compile(b, "prog.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


env_global = None


def run_program(code, stdin=""):
    """Run code with env.python; return stdout or None on failure."""
    try:
        r = env_global.python(code, stdin)
    except Exception:
        return None
    if r.get("stderr"):
        return None
    return r.get("stdout", "")


def clean_answer(s):
    """Strip common wrappers and formatting from an answer."""
    if s is None:
        return None
    s = s.strip()
    # Remove markdown boxes and LaTeX wrappers
    s = re.sub(r"\\boxed\{(.*)\}", r"\1", s)
    s = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"\1/\2", s)
    s = s.replace("\\(", "").replace("\\)", "").replace("\\[", "").replace("\\]", "")
    s = s.strip().strip("`").strip()
    # Remove surrounding quotes
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1]
    return s.strip()


def looks_like_answer(s):
    """Heuristic: is this a plausible final answer (not an empty/error/placeholder)?"""
    if not s:
        return False
    s = s.strip()
    if len(s) == 0 or len(s) > 600:
        return False
    low = s.lower()
    bad_markers = [
        "i cannot", "i can't", "sorry", "as an ai", "i'm not sure",
        "traceback", "error:", "exception",
    ]
    for b in bad_markers:
        if b in low:
            return False
    return True


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    global env_global
    env_global = env

    candidates = []

    # Attempt 1: ask the small model for a short Python program that computes the answer.
    prog_prompt = (
        "Write a short, correct Python 3 program (standard library only) that computes the answer to the task below and prints it.\n"
        "Print ONLY the final answer, with no extra words, no explanation, no markdown.\n"
        "Read no input; hardcode the task's data. Be careful with arithmetic, fractions (use fractions.Fraction), bases, and exact formatting.\n"
        "Reply with only a ```python code block.\n\n"
        "TASK:\n" + task
    )
    reply = env.small(prog_prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    if code:
        out = run_program(code)
        if out is not None:
            out = clean_answer(out)
            if looks_like_answer(out):
                candidates.append(out)

    # Attempt 2: ask the small model to reason step by step and give the final answer directly.
    ans_prompt = (
        "Solve the task below carefully. Think step by step, then give the final answer on its own last line.\n"
        "Follow the task's requested output format exactly. Reply with only the final answer.\n\n"
        "TASK:\n" + task
    )
    reply2 = env.small(ans_prompt, temperature=0.0, max_tokens=400)
    lines = [clean_answer(l) for l in reply2.strip().splitlines() if l.strip()]
    if lines:
        last = lines[-1]
        if looks_like_answer(last):
            candidates.append(last)

    # Attempt 3: another program attempt with a different framing, more explicit about edge cases.
    prog_prompt2 = (
        "Write a Python 3 program that solves the task below exactly and prints the final answer.\n"
        "Be careful with edge cases: parity, negative numbers, fractions reduced to lowest terms, bases > 10 using lowercase letters, "
        "exact requested formatting (e.g. comma-separated lists, single words, reduced fractions).\n"
        "Print ONLY the answer. Reply with only a ```python code block.\n\n"
        "TASK:\n" + task
    )
    reply3 = env.small(prog_prompt2, temperature=0.0, max_tokens=400)
    code3 = extract_code(reply3)
    if code3:
        out3 = run_program(code3)
        if out3 is not None:
            out3 = clean_answer(out3)
            if looks_like_answer(out3):
                candidates.append(out3)

    # Prefer the first program-derived candidate; otherwise the direct answer; otherwise last resort.
    if candidates:
        return candidates[0]

    # Last resort: return cleaned last line of the direct reply, else the raw reply.
    if lines:
        return lines[-1]
    return clean_answer(reply2) or reply2.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:8]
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
