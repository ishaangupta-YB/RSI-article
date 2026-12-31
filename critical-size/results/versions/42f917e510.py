
"""Version 2: use the small model to write a Python program, run it, verify/repair, and fall back to direct answers."""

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


def extract_code(reply):
    """Pull a python code block out of a reply, or the whole reply if it looks like code."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            if "print" in parts[i] or "import" in parts[i] or "=" in parts[i]:
                return parts[i]
    return reply


def run_code(code, env):
    """Run code and return stdout, or None on failure."""
    try:
        res = env.python(code)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None
    return out


def looks_like_answer_prose(out):
    """Detect when the model printed an explanation instead of a bare answer."""
    if not out:
        return True
    if len(out) > 200:
        return True
    bad_markers = ["\\[", "\\]", "**", "Step ", "To convert", "we can use", "Let me", "Explanation", "```"]
    return any(m in out for m in bad_markers)


def clean(out):
    """Trim a model output down to a plausible final answer."""
    if out is None:
        return None
    out = out.strip()
    # take last non-empty line if multi-line
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    # prefer a line that looks like a short answer
    for l in reversed(lines):
        if len(l) <= 120 and not l.startswith(("#", "print", ">>>")):
            return l
    return lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: ask the small model for a program that prints the answer.
    prompt = (
        "Write a short Python 3 program that computes the answer to the task below and prints it "
        "(print ONLY the final answer, no explanation, no markdown). Use only the standard library.\n"
        "If the task asks for a fraction, print it as e.g. 3/4. If it asks for a probability as a decimal, "
        "print the decimal. If it asks for text, print only the text.\n\n"
        "Task: " + task + "\n\n"
        "Reply with only a ```python code block."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    out = run_code(code, env)
    out_clean = clean(out)
    if out_clean and not looks_like_answer_prose(out_clean):
        return out_clean

    # Attempt 2: ask for a program again, with a nudge toward care with arithmetic.
    prompt2 = (
        "Write a Python 3 program that solves the task below and prints ONLY the final answer. "
        "Be careful with arithmetic, bit operations, counting, base conversion, and probability. "
        "Use fractions.Fraction for exact fractions. Standard library only.\n\n"
        "Task: " + task + "\n\n"
        "Reply with only a ```python code block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = extract_code(reply2)
    out2 = run_code(code2, env)
    out2_clean = clean(out2)
    if out2_clean and not looks_like_answer_prose(out2_clean):
        return out2_clean

    # Attempt 3: ask for the answer directly.
    reply3 = env.small(
        "Solve the task below and reply with ONLY the final answer, no explanation.\n\n"
        "Task: " + task + "\n\nFinal answer:",
        temperature=0.0,
        max_tokens=400,
    )
    c3 = clean(reply3)
    if c3:
        return c3
    return (reply3 or "").strip()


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
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
