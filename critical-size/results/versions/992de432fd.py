
"""Version 1: computational-first solver."""

FENCE = "`" * 3

import re
import math
from itertools import combinations, product
from fractions import Fraction
from collections import Counter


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


# --- Task-type detection helpers ---

def looks_computational(task):
    """Heuristic: does this task look like it needs computation?"""
    t = task.lower()
    # Counting, arithmetic, probability, string ops, ciphers
    keywords = [
        "how many", "count", "minimum", "maximum", "sum", "product",
        "probability", "odds", "fraction", "swap", "decrypt", "encrypt",
        "caesar", "cipher", "binary", "alternating", "appear",
        "calculate", "compute", "find the", "determine",
        "fibonacci", "prime", "factorial", "gcd", "lcm",
        "sort", "reverse", "palindrome", "anagram",
        "dice", "die", "roll", "coin",
        "string", "character", "letter", "word",
        "given", "return", "output",
    ]
    return any(k in t for k in keywords)


def try_computational(task, env):
    """Try to solve the task by writing and running a Python program."""
    # Ask the small model to write a Python program
    prompt = (
        "Write a Python program that solves this task. "
        "The program should read from stdin if needed, or have the input hardcoded, "
        "and print only the final answer to stdout.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only the Python code in a ```python block, no explanation."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        # Extract code
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0]
        elif "```" in reply:
            code = reply.split("```")[1].split("```")[0]
        else:
            code = reply
        code = code.strip()
        if not code:
            return None
        # Try to run it
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            # Take the last non-empty line as the answer
            lines = [l.strip() for l in stdout.split("\n") if l.strip()]
            if lines:
                return lines[-1]
    except Exception:
        pass
    return None


def try_small_model(task, env, n=2):
    """Ask the small model, possibly multiple times for self-consistency."""
    answers = []
    for _ in range(n):
        try:
            ans = env.small(
                task + "\n\nReply with only the final answer, nothing else.",
                max_tokens=350
            )
            ans = ans.strip()
            if ans:
                answers.append(ans)
        except Exception:
            pass
    if not answers:
        return ""
    # Return most common answer
    counter = Counter(answers)
    return counter.most_common(1)[0][0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Try computational approach first
    if looks_computational(task):
        ans = try_computational(task, env)
        if ans:
            return ans

    # Strategy 2: Fall back to small model with self-consistency
    return try_small_model(task, env, n=2)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
