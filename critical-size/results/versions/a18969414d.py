
import re
from fractions import Fraction
from itertools import product

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy 1: Ask LLM to write Python code to solve it
    prompt = f"""Solve this problem by writing a Python program that computes the answer.

Task: {task}

Write a Python program that:
1. Parses/understands the problem
2. Computes the answer
3. Prints ONLY the final answer (no extra text, no units unless asked)

Reply with a complete Python program in a ```python code block."""

    try:
        reply = env.small(prompt, max_tokens=400)
        code = extract_code(reply)
        if code:
            result = env.python(code, stdin="")
            answer = result["stdout"].strip()
            if answer and not result["stderr"]:
                return answer
    except:
        pass
    
    # Strategy 2: Direct answer from LLM
    try:
        return env.small(task + "\n\nReply with only the final answer.", max_tokens=100)
    except:
        return ""


def extract_code(reply):
    """Extract Python code from a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
    if not parts:
        return None
    code = parts[0].split(FENCE, 1)[0]
    try:
        compile(code, "agent.py", "exec")
        return code
    except:
        return None


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) + 
        ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKEY INSIGHT: The small LLM fails at arithmetic and precise computation. "
        + "Use Python to compute answers whenever possible. Have the LLM write code that solves the problem, then run it."
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]
