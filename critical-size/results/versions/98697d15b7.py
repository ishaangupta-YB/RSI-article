
"""Version 2: better format detection, reasoning prompts, and verification."""

import re
import math

FENCE = "`" * 3


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts2 = reply.split(FENCE)[1:]
        if len(parts2) >= 2:
            return parts2[0]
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


def detect_format(task):
    """Detect required output format from task text."""
    t = task.lower()
    if "hexadecimal" in t or "hex value" in t or "hexidecimal" in t or "in hex" in t:
        return "hex"
    if "reply only with the word" in t or "respond only with the word" in t:
        return "word"
    if "probability" in t:
        return "decimal"
    return None


def format_answer(val, fmt):
    """Format a numeric answer according to required format."""
    if fmt == "hex":
        try:
            n = int(val)
            if n < 0:
                return hex(n)
            return hex(n)
        except (ValueError, TypeError):
            return val
    return val


def try_python(task, env):
    """Try to answer by writing a small Python program. Return None if unsure."""
    fmt = detect_format(task)
    format_hint = ""
    if fmt == "hex":
        format_hint = "\nThe answer must be a hexadecimal value like 0x72e or -0x3. Use hex() to format."
    elif fmt == "word":
        format_hint = "\nThe answer must be a single word."

    prompt = (
        "Write a short Python 3 script that computes and prints the answer to this problem.\n"
        "Print ONLY the answer, nothing else. Use only the standard library.\n"
        "If the task is a logic puzzle, riddle, or word problem that cannot be computed, print nothing.\n"
        + format_hint
        + "\n\nTASK:\n" + task + "\n\n"
        "Reply with only the code in a python code block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    parts = reply.split(FENCE + "python")
    if len(parts) < 2:
        parts = reply.split(FENCE)
        if len(parts) < 3:
            return None
        code = parts[1]
    else:
        code = parts[1].split(FENCE, 1)[0]
    if not code.strip():
        return None
    try:
        r = env.python(code, stdin="")
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    if not out:
        return None
    for line in out.splitlines():
        line = line.strip()
        if line:
            if fmt == "hex" and not line.startswith("0x") and not line.startswith("-0x"):
                try:
                    n = int(line)
                    return hex(n)
                except ValueError:
                    pass
            return line
    return None


def direct_answer(task, env):
    """Ask the small model directly with a reasoning prompt."""
    prompt = (
        "Solve this problem carefully. Think step by step, then give the final answer.\n"
        "End your response with 'ANSWER: <final answer>' on its own line.\n"
        "The final answer should be concise - just the value or word asked for.\n\n"
        + task
    )
    reply = env.small(prompt, max_tokens=400)
    # Try to extract ANSWER: line
    for line in reply.splitlines():
        if line.strip().upper().startswith("ANSWER:"):
            return line.strip()[7:].strip()
    # Fall back to last non-empty line
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return reply.strip()


def is_computation(task):
    """Heuristic: is this likely a pure computation task?"""
    t = task.lower()
    # Contains math operators and numbers, no obvious riddle words
    riddle_words = ["how many sisters", "what is", "who", "relationship", "probability of getting"]
    if any(w in t for w in riddle_words):
        return False
    if re.search(r"[0-9a-fx]+\s*[\+\-\*/]\s*[0-9a-fx]+", task):
        return True
    return False


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    ans = None

    # Try Python for computation-like tasks
    if is_computation(task):
        try:
            ans = try_python(task, env)
        except Exception:
            ans = None
        if ans:
            return ans

    # Direct answer with reasoning
    try:
        direct = direct_answer(task, env)
        if direct:
            return direct
    except Exception:
        pass

    # Last resort: try Python anyway
    if not is_computation(task):
        try:
            ans = try_python(task, env)
        except Exception:
            ans = None
        if ans:
            return ans

    return ans or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
