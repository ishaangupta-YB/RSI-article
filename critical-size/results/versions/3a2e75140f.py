
"""Version 6: write a solver program with the small model, run it, and verify results
with cheap Python checks. Falls back to careful direct reasoning prompts.
Also includes a direct-answer path that cleans up verbose model output."""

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
    """Extract a python code block from a reply (for solver programs)."""
    if reply is None:
        return None
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        for p in parts:
            code = p.split(FENCE, 1)[0]
            try:
                compile(code, "solver.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    if FENCE in reply:
        parts = reply.split(FENCE)[1:]
        for i in range(0, len(parts) - 1, 2):
            code = parts[i + 1]
            try:
                compile(code, "solver.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "solver.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def run_code(env, code):
    """Run a solver program and return its stdout lines (cleaned)."""
    if not code:
        return []
    try:
        res = env.python(code)
    except Exception:
        return []
    out = (res.get("stdout") or "").strip()
    if not out:
        return []
    return [l.strip() for l in out.splitlines() if l.strip()]


def looks_like_answer(s):
    """Cheap sanity filter: reject code, explanations, and empty strings."""
    if not s:
        return False
    s = s.strip()
    if not s:
        return False
    bad_starts = ("```", "def ", "import ", "print(", "Here", "The answer is", "Answer:")
    for b in bad_starts:
        if s.startswith(b):
            return False
    # reject outputs that look like LaTeX boxed or contain "Therefore"
    if "\\boxed" in s or "Therefore" in s or "the base-" in s.lower() and "is" in s.lower() and "\\" in s:
        return False
    if len(s) > 2000:
        return False
    return True


def clean_direct(reply):
    """Clean up a direct answer from the small model."""
    if not reply:
        return ""
    r = reply.strip()
    # If boxed, extract content
    if "\\boxed{" in r:
        try:
            start = r.index("\\boxed{") + 7
            depth = 1
            i = start
            while i < len(r) and depth > 0:
                if r[i] == "{":
                    depth += 1
                elif r[i] == "}":
                    depth -= 1
                i += 1
            return r[start:i - 1].strip()
        except Exception:
            pass
    # take last non-empty line if multi-line and it looks like an answer
    lines = [l.strip() for l in r.splitlines() if l.strip()]
    if not lines:
        return ""
    # Prefer a line that is short and not prose
    for l in reversed(lines):
        if len(l) <= 120 and not l.endswith(":") and not l.startswith(("The ", "Therefore", "So ", "Thus ")):
            return l
    return lines[-1]


def solve(task, env):
    """Answer one task by asking the small model to write a Python program that computes it."""
    prompt = (
        "Write a short Python 3 program that solves the task below and prints ONLY the final answer "
        "(no explanation, no quotes, no extra text) to stdout. Use only the standard library. "
        "Be careful with arithmetic, bases, big integers, exact fractions, and edge cases. "
        "If the task is a word problem, reason step by step in code before printing. "
        "If the task asks for text (decryption, translation, etc.), implement the transformation in code. "
        "If the task asks to reverse a list, reverse it. If it asks for a relationship, output only the relationship word.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    lines = run_code(env, code)
    if lines:
        ans = lines[-1]
        if looks_like_answer(ans):
            return ans

    # Second attempt: ask for a program again but with a hint to double-check.
    prompt2 = (
        "Write a Python 3 program that solves the task below and prints ONLY the final answer to stdout. "
        "Think carefully about the problem statement and handle edge cases. "
        "Use only the standard library. Do not print anything else. "
        "If the task asks for a list, print the list items separated by ', '. "
        "If the task asks for a relationship, print just the relationship word.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = extract_code(reply2)
    lines2 = run_code(env, code2)
    if lines2:
        ans = lines2[-1]
        if looks_like_answer(ans):
            return ans

    # Fallback: ask the model directly for the answer.
    reply3 = env.small(
        "Solve this task carefully. Think step by step, then reply with ONLY the final answer, nothing else. "
        "Do not include units, explanations, or LaTeX. If the answer is a list, separate items with ', '. "
        "If the answer is a single word, reply with just that word.\n\n"
        + task,
        temperature=0.0,
        max_tokens=300,
    )
    cleaned = clean_direct(reply3)
    if cleaned:
        return cleaned
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
