
"""Version 2: Multi-strategy solver with verification and better routing."""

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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.strip()

    # Try multiple strategies in order, take first confident answer
    strategies = [
        _try_ciphers,
        _try_computation,
        _try_reasoning,
    ]
    for strat in strategies:
        ans = strat(t, env)
        if ans is not None:
            return ans
    return ""


def _try_ciphers(task, env):
    """Detect and solve ciphers directly in Python."""
    tl = task.lower()
    if "caesar" in tl or "cipher" in tl or "decrypt" in tl:
        code = '''
import sys
task = """''' + task.replace('"', '\\"') + '''"""
# Find the cipher text (usually uppercase words)
import re
words = re.findall(r'[A-Z]{3,}', task)
cipher = " ".join(words)
if cipher:
    best = None
    best_score = -1
    for shift in range(26):
        out = []
        for ch in cipher:
            if 'A' <= ch <= 'Z':
                out.append(chr((ord(ch) - 65 - shift) % 26 + 65))
            else:
                out.append(ch)
        result = "".join(out)
        # Score by common English words
        common = ["THE", "AND", "ALL", "OF", "TO", "IN", "IS", "IT", "A", "BE", "AS", "AT", "SO", "WE", "BY"]
        score = sum(1 for w in common if w in result.split())
        if score > best_score:
            best_score = score
            best = result
    print(best)
'''
        r = env.python(code)
        out = r["stdout"].strip()
        if out:
            return out
    return None


def _try_computation(task, env):
    """Detect computational/math tasks and solve with Python."""
    tl = task.lower()
    math_keywords = [
        "probability", "calculate", "compute", "how many", "total",
        "sum", "product", "percentage", "percent", "average", "mean",
        "median", "convert", "base-", "reverse", "count", "equation",
        "solve for", "what is", "net proceeds", "fee", "cost",
        "flips", "coin", "dice", "factorial", "binomial",
    ]
    if not any(k in tl for k in math_keywords):
        return None

    # Ask LLM to write a Python program
    prompt = (
        task
        + "\n\nWrite a complete Python program that computes the answer. "
        + "Print ONLY the final answer, nothing else. No explanation."
    )
    reply = env.small(prompt, max_tokens=400)

    # Extract code
    code = None
    if "```" in reply:
        parts = reply.split("```")
        for i in range(1, len(parts), 2):
            c = parts[i]
            if c.startswith("python"):
                c = c[6:]
            if c.strip():
                code = c
                break
    else:
        code = reply

    if code:
        r = env.python(code)
        out = r["stdout"].strip()
        if out and not r["stderr"].strip():
            return out.split("\n")[-1]
        # Try with stderr ignored
        if out:
            return out.split("\n")[-1]

    return None


def _try_reasoning(task, env):
    """Use LLM for reasoning/knowledge tasks."""
    prompt = task + "\n\nAnswer concisely. Give ONLY the final answer, no explanation."
    return env.small(prompt, max_tokens=200).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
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
        + "\n\nYOUR CURRENT FILE:\n"
        + source
        + "\n\nYOUR SCORE: "
        + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one "
        + FENCE
        + "python code block."
    )
    return extract(env.big(prompt))
