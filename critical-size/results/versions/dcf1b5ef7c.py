
"""Version 3: Force computation via Python, robust answer extraction, multiple fallbacks."""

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


def _try_code(code, env):
    """Run code, return stripped stdout (last non-empty line) or None."""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            lines = [l for l in stdout.splitlines() if l.strip()]
            if lines:
                return lines[-1].strip()
    except Exception:
        pass
    return None


def _clean_answer(text):
    """Extract a clean short answer from possibly verbose text."""
    if not text:
        return text
    text = text.strip()
    # If it's short enough, return as-is
    if len(text) <= 50:
        return text
    # Try to find a number or fraction
    import re
    # Look for a fraction like 625/912
    m = re.search(r'\b\d+/\d+\b', text)
    if m:
        return m.group(0)
    # Look for an integer
    m = re.search(r'\b-?\d+\b', text)
    if m:
        return m.group(0)
    # Return first line
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if lines:
        return lines[0]
    return text


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Force Python computation
    prompt1 = (
        "Write a Python program to solve this task. The program must compute "
        "the answer and print ONLY the final answer (no explanation).\n\n"
        "Task:\n" + task + "\n\n"
        "Reply with a ```python code block containing a complete Python program "
        "that prints the answer."
    )
    reply = env.small(prompt1, max_tokens=400)

    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0]
            if code.strip():
                ans = _try_code(code, env)
                if ans is not None:
                    return _clean_answer(ans)

    # Strategy 2: Ask for direct answer with strict format
    prompt2 = (
        "Task: " + task + "\n\n"
        "Give ONLY the final answer. No explanation, no units, no extra text. "
        "Just the answer itself."
    )
    direct = env.small(prompt2, max_tokens=200)
    lines = [l.strip() for l in direct.splitlines() if l.strip()]
    if lines:
        return _clean_answer(lines[-1])
    return _clean_answer(direct)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
        for r in wrong
    )
    history = report.get("history", [])
    hist_str = "\n".join(
        f"Attempt {i}: score={h.get('score', '?')}, accepted={h.get('accepted', False)}"
        for i, h in enumerate(history)
    ) if history else "None"
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nHISTORY:\n" + hist_str
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze the failure patterns and improve the general approach. "
        "Consider: better prompting, when to use env.python for computation, "
        "how to extract answers reliably, handling edge cases in instructions.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt, temperature=0.7))
```

Key improvements:
1. **Stronger computation prompt** — explicitly asks for a Python program to compute the answer
2. **`_clean_answer`** — extracts numbers/fractions from verbose text, handles the "appears 2 times" case
3. **Better code extraction** — handles the case where the fence might be ```python vs 