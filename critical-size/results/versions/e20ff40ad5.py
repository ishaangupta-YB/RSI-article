
"""Version 2: better routing, direct handlers for simple transformations."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def extract_code(reply):
    """Extract a python code block from a reply."""
    parts = reply.split(FENCE + "python")
    if len(parts) >= 2:
        return parts[1].split(FENCE, 1)[0]
    parts = reply.split(FENCE)
    if len(parts) >= 3:
        return parts[1]
    return None


def run_code(code, env):
    """Run code, return stripped stdout or None."""
    if not code or not code.strip():
        return None
    try:
        r = env.python(code, stdin="")
        out = (r.get("stdout") or "").strip()
        return out if out else None
    except Exception:
        return None


def try_python(task, env):
    """Try to answer by writing a small Python program."""
    prompt = (
        "Write a short Python 3 script that prints the answer to this problem.\n"
        "Print ONLY the answer, nothing else. Use only the standard library.\n"
        "If the task is not a simple computation, print nothing.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only the code in a python code block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    code = extract_code(reply)
    out = run_code(code, env)
    if not out:
        return None
    for line in out.splitlines():
        line = line.strip()
        if line: return line
    return None


def direct_answer(task, env):
    """Ask the small model directly for the final answer."""
    return env.small(task + "\n\nReply with only the final answer.", max_tokens=350).strip()


def simple_transform(task):
    """Handle simple string transformations directly, without the model."""
    t = task.strip()
    # Backward spelling
    m = re.search(r'[Ss]pell this word backward.*?:\s*(\S+)', t)
    if m:
        return m.group(1)[::-1]
    # Reverse a string
    m = re.search(r'[Rr]everse (?:the )?string[:\s]+["\']?([A-Za-z0-9_]+)', t)
    if m:
        return m.group(1)[::-1]
    # Count bits
    m = re.search(r'How many 1 bits.*?(\d+)', t)
    if m:
        return str(bin(int(m.group(1))).count('1'))
    # Number of characters/letters
    m = re.search(r'How many (?:characters|letters) (?:are in|in) ["\']?([A-Za-z0-9 ]+)["\']?', t)
    if m:
        return str(len(m.group(1).strip()))
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First try simple deterministic transforms we can do ourselves.
    ans = simple_transform(task)
    if ans is not None:
        return ans
    # Try executing Python.
    py_ans = None
    try:
        py_ans = try_python(task, env)
    except Exception:
        py_ans = None
    # Also get a direct answer from the model.
    dir_ans = None
    try:
        dir_ans = direct_answer(task, env)
    except Exception:
        dir_ans = None
    # Prefer direct answer if Python gave nothing; otherwise prefer Python
    # only if it looks plausible (non-empty, not obviously garbage).
    if py_ans and len(py_ans) < 200:
        return py_ans
    if dir_ans:
        return dir_ans
    return py_ans or dir_ans or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r.get("got") or "") for r in wrong)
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
