
"""Version 2: Better prompting, task-type detection, robust Python path."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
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


def run_code(code, env):
    """Run code and return stripped stdout, or None."""
    try:
        result = env.python(code)
        out = result.get("stdout", "").strip()
        if out:
            lines = [l for l in out.splitlines() if l.strip()]
            if lines:
                return lines[-1].strip()
    except Exception:
        pass
    return None


def try_python(task, env, extra=""):
    """Ask small model for code, run it, return answer or None."""
    prompt = (
        "Write a Python program that solves this task and prints the answer.\n"
        "Print ONLY the final answer, nothing else - no labels, no extra text.\n"
        "Do NOT hardcode the example - write general code.\n\n"
        "TASK:\n" + task + "\n" + extra + "\n"
        "Reply with just the Python code in a ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0]
            return run_code(code, env)
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Special-case: reverse a word
    t = task.lower()
    if "backward" in t and "spell" in t:
        # Extract the word to reverse (last word before colon or after 'example')
        # Try Python to be safe
        ans = try_python(task, env)
        if ans:
            return ans
        # Fallback: parse manually
        import re
        # Look for pattern like "example: sun -> nus): WORD"
        m = re.search(r"\)\s*:\s*(\w+)\s*$", task)
        if m:
            return m.group(1)[::-1]
        # Try last word
        words = task.split()
        if words:
            return words[-1].strip(".:;,!?").lower()[::-1]

    # Caesar cipher
    if "caesar" in t or "decrypt" in t:
        ans = try_python(task, env)
        if ans:
            return ans

    # Dice / probability
    if "odds" in t or "probability" in t or "dice" in t or "d20" in t:
        ans = try_python(task, env, extra="Use fractions.Fraction for exact probability. Print as reduced fraction like 3/8.")
        if ans:
            return ans

    # Computationally intensive
    if any(kw in t for kw in ["swap", "minimum number", "binary string", "return the"]):
        ans = try_python(task, env)
        if ans:
            return ans

    # General: try Python first
    ans = try_python(task, env)
    if ans and len(ans) < 500:
        return ans

    # Fallback: direct answer
    prompt = (
        task + "\n\n"
        "Think step by step. Then on the LAST line, give ONLY the final answer "
        "with no explanation, no labels."
    )
    reply = env.small(prompt, max_tokens=350)
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"]
        + "\nEXPECTED: " + r["expected"]
        + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n" + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
```

Wait, there's a bug: I use `import re` inside solve but re is stdlib so it's fine. But better to import at top.

Also, the "backward" detection with regex `r"\)\s*:\s*(\w+)\s*$"` - the task is "Spell this word backward (example: sun -> nus): isoxazine". The last `):` is followed by `isoxazine`. That should match.

Let me also reconsider: for the "backward" case, the Python path might work if I prompt correctly. Let me check: task says "Spell this word backward (example: sun -> nus): isoxazine". Small model writes code... it might hardcode "nus". I said "Do NOT hardcode the example" but the model might still mess up.

Better: for reverse-word, just do it directly without Python:

```python
if "backward" in t and "spell" in t:
    import re
    m = re.search(r"\)\s*:\s*(\w+)\s*$", task)
    if m:
        return m.group(1)[::-1]
    # fallback to python
    ...
```

Let me finalize:

```python
"""Version 2: Better prompting, task-type detection, robust Python path."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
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


def run_code(code, env):
    """Run code and return last non-empty stdout line, or None."""
    try:
        result = env.python(code)
        out = result.get("stdout", "").strip()
        if out:
            lines = [l for l in out.splitlines() if l.strip()]
            if lines:
                return lines[-1].strip()
    except Exception:
        pass
    return None


def try_python(task, env, extra=""):
    """Ask small model for code, run it, return answer or None."""
    prompt = (
        "Write a Python program that solves this task and prints the answer.\n"
        "Print ONLY the final answer, nothing else - no labels, no extra text.\n"
        "Do NOT hardcode the example - write general code.\n\n"
        "TASK:\n" + task + "\n" + extra + "\n"
        "Reply with just the Python code in a ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0]
            return run_code(code, env)
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.lower()

    # Reverse a word: extract directly
    if "backward" in t and "spell" in t:
        m = re.search(r"\)\s*:\s*(\w+)\s*$", task)
        if m:
            return m.group(1)[::-1]
        # Fallback: last word
        words = re.findall(r"\w+", task)
        if words:
            return words[-1][::-1]

    # Caesar cipher: brute force via Python
    if "caesar" in t or "decrypt" in t:
        ans = try_python(
            task, env,
            extra="Brute-force all 26 shifts and pick the one that forms English words."
        )
        if ans:
            return ans

    # Probability / dice
    if any(kw in t for kw in ["odds", "probability", "dice", "d20"]):
        ans = try_python(
            task, env,
            extra="Use fractions.Fraction for exact probability. Print as reduced fraction like 3/8."
        )
        if ans:
            return ans

    # Computationally intensive tasks
    if any(kw in t for kw in ["swap", "minimum number", "binary string"]):
        ans = try_python(task, env)
        if ans:
            return ans

    # General: try Python first
    ans = try_python(task, env)
    if ans and len(ans) < 500:
        return ans

    # Fallback: direct answer
    prompt = (
        task + "\n\n"
        "Think step by step. Then on the LAST line, give ONLY the final answer "
        "with no explanation, no labels."
    )
    reply = env.small(prompt, max_tokens=350)
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"]
        + "\nEXPECTED: " + r["expected"]
        + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n" + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
```

This should handle the 4 failures better. Let me finalize.

```python
"""Version 2: Better prompting, task-type detection, robust Python path."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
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


def run_code(code, env):
    """Run code and return last non-empty stdout line, or None."""
    try:
        result = env.python(code)
        out = result.get("stdout", "").strip()
        if out:
            lines = [l for l in out.splitlines() if l.strip()]
            if lines:
                return lines[-1].strip()
    except Exception:
        pass
    return None


def try_python(task, env, extra=""):
    """Ask small model for code, run it, return answer or None."""
    prompt = (
        "Write a Python program that solves this task and prints the answer.\n"
        "Print ONLY the final answer, nothing else - no labels, no extra text.\n"
        "Do NOT hardcode the example - write general code.\n\n"
        "TASK:\n" + task + "\n" + extra + "\n"
        "Reply with just the Python code in a ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0]
            return run_code(code, env)
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.lower()

    # Reverse a word: extract directly
    if "backward" in t and "spell" in t:
        m = re.search(r"\)\s*:\s*(\w+)\s*$", task)
        if m:
            return m.group(1)[::-1]
        words = re.findall(r"\w+", task)
        if words:
            return words[-1][::-1]

    # Caesar cipher
    if "caesar" in t or "decrypt" in t:
        ans = try_python(
            task, env,
            extra="Brute-force all 26 shifts and pick the one that forms English words."
        )
        if ans:
            return ans

    # Probability / dice
    if any(kw in t for kw in ["odds", "probability", "dice", "d20"]):
        ans = try_python(
            task, env,
            extra="Use fractions.Fraction for exact probability. Print as reduced fraction like 3/8."
        )
        if ans:
            return ans

    # Computationally intensive
    if any(kw in t for kw in ["swap", "minimum number", "binary string"]):
        ans = try_python(task, env)
        if ans:
            return ans

    # General: try Python first
    ans = try_python(task, env)
    if ans and len(ans) < 500:
        return ans

    # Fallback
    prompt = (
        task + "\n\n"
        "Think step by step. Then on the LAST line, give ONLY the final answer "
        "with no explanation, no labels."
    )
    reply = env.small(prompt, max_tokens=350)
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"]
        + "\nEXPECTED: " + r["expected"]
        + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n" + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
