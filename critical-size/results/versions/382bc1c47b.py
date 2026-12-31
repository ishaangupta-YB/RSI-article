
"""Version 2. Improved solve() to reliably generate and execute Python code for computation-heavy tasks."""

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


def _extract_code(reply):
    """Extract python code from a model reply, trying multiple fenced forms."""
    if not reply:
        return ""
    text = reply
    # Try ```python ... ```
    if "```python" in text:
        try:
            return text.split("```python", 1)[1].split("```", 1)[0].strip()
        except IndexError:
            pass
    # Try ``` ... ```
    if "```" in text:
        try:
            return text.split("```", 1)[1].split("```", 1)[0].strip()
        except IndexError:
            pass
    # Strip common prefixes
    lines = text.strip().splitlines()
    # Remove leading prose lines that don't look like code
    start = 0
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith(("import ", "from ", "def ", "print", "#", "for ", "while ", "if ", "x ", "s ", "n ", "a ", "result", "answer", "count", "total")):
            start = i
            break
    return "\n".join(lines[start:]).strip()


def _run_code(env, code):
    """Run code, return (stdout, ok)."""
    if not code or not code.strip():
        return "", False
    try:
        res = env.python(code)
    except Exception:
        return "", False
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if out and not err:
        return out, True
    if out:
        # Sometimes warnings go to stderr but stdout is still valid
        return out, True
    return "", False


def solve(task, env):
    """
    Solve a task by having the small model write a Python program,
    executing it, and returning the printed answer.
    """
    # First attempt: ask for a self-contained script that prints only the answer.
    prompt1 = (
        "You are a Python programmer. Write a complete, runnable Python program "
        "that solves the following task. The program must compute the answer exactly "
        "using Python (do arithmetic in code, don't do it mentally). "
        "It must print ONLY the final answer to stdout, with no extra text, labels, or explanation. "
        "Use only the Python standard library.\n\n"
        "TASK:\n" + task + "\n\n"
        "Respond with only a ```python code block containing the program."
    )
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=400)
    code1 = _extract_code(reply1)
    out1, ok1 = _run_code(env, code1)
    if ok1 and out1:
        return out1.splitlines()[-1].strip() if "\n" in out1 else out1.strip()

    # Second attempt: more explicit, with hints about common pitfalls.
    prompt2 = (
        "Write a Python script that computes the exact answer to the task below. "
        "Rules:\n"
        "- Do all math/counting inside the code (use loops, fractions, itertools, etc.).\n"
        "- Print ONLY the final answer, exactly as the task requests (e.g., a fraction like 3/4, a number, a hex string like 0x1a, or a comma-separated list).\n"
        "- No explanatory text, no labels like 'Answer:'.\n"
        "- Standard library only.\n\n"
        "TASK:\n" + task + "\n\n"
        "Output only the code, inside a ```python block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = _extract_code(reply2)
    out2, ok2 = _run_code(env, code2)
    if ok2 and out2:
        return out2.splitlines()[-1].strip() if "\n" in out2 else out2.strip()

    # Third attempt: repair the previous code if we have something, else direct answer.
    if code1 or code2:
        bad = code2 or code1
        prompt3 = (
            "The following Python code did not produce a valid answer. "
            "Fix it so it prints ONLY the final answer to the task. "
            "Return only the corrected code in a ```python block.\n\n"
            "TASK:\n" + task + "\n\n"
            "BROKEN CODE:\n" + bad
        )
        reply3 = env.small(prompt3, temperature=0.0, max_tokens=400)
        code3 = _extract_code(reply3)
        out3, ok3 = _run_code(env, code3)
        if ok3 and out3:
            return out3.splitlines()[-1].strip() if "\n" in out3 else out3.strip()

    # Fallback: ask the small model directly for the answer.
    fallback = env.small(
        "Answer the following task. Reply with ONLY the final answer, nothing else.\n\n" + task,
        temperature=0.0,
        max_tokens=200,
    )
    return (fallback or "").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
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
        + "\n\nKey advice: the small model is good at writing short Python programs but bad at "
        "mental arithmetic, spelling, and counting. So solve() should ask the small model to WRITE CODE "
        "that computes the answer, run it with env.python, and return the printed output. Handle retries "
        "and fallbacks. Make sure the code prints only the answer. Improve the prompt to the small model "
        "so it reliably produces runnable code for counting, probability, string manipulation, bit "
        "operations, base conversions, and list reversal. Pay attention to exact output format requested "
        "by the task (e.g., '0x' prefix for hex, reduced fraction, comma-separated list with spaces).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
