
"""Version 2: write small Python programs to solve tasks, then verify/repair."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
    blocks = []
    if FENCE + "python" in reply:
        joined = (FENCE + "python").join(parts).rsplit(FENCE, 1)[0]
        blocks.append(joined)
    blocks += [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0] if blocks else reply


def extract_code(reply):
    """Extract a Python code block from a small-model reply."""
    if FENCE in reply:
        parts = reply.split(FENCE)
        best = None
        for i in range(1, len(parts), 2):
            block = parts[i]
            nl = block.find("\n")
            if nl != -1 and block[:nl].strip().lower() in ("python", "py", "python3"):
                block = block[nl + 1:]
            try:
                compile(block, "x.py", "exec")
            except (SyntaxError, ValueError):
                continue
            if best is None or len(block) > len(best):
                best = block
        if best is not None:
            return best
    try:
        compile(reply, "x.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def looks_like_reasoning(text):
    """Detect if the model returned reasoning instead of a final answer."""
    t = text.strip().lower()
    markers = [
        "let's", "let me", "we need", "we can", "first,", "step 1", "step 1:",
        "therefore,", "so the", "to find", "we calculate", "calculate",
        "the final answer is", "the answer is", "thus,", "hence,",
    ]
    # If it contains code fences or is very long, likely reasoning
    if FENCE in text:
        return True
    if len(text) > 400:
        return True
    for m in markers:
        if m in t and len(t) > 60:
            return True
    return False


def clean_answer(text):
    """Strip common wrappers like 'The answer is X' or code fences."""
    t = text.strip()
    # Remove code fences
    if FENCE in t:
        blocks = extract_code(t)
        if blocks:
            t = blocks.strip()
    # Remove common prefixes
    for prefix in [
        "the final answer is", "the answer is", "final answer:",
        "answer:", "result:", "output:",
    ]:
        low = t.lower()
        if low.startswith(prefix):
            t = t[len(prefix):].strip()
            if t.startswith(":") or t.startswith("="):
                t = t[1:].strip()
    # Strip trailing explanation after a blank line or period-heavy sentence
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if lines:
        # If the first line is short and looks like an answer, use it
        first = lines[0]
        if len(first) <= 200 and not looks_like_reasoning(first):
            # Prefer the last non-empty line if first looks like reasoning
            if looks_like_reasoning(first) and len(lines) > 1:
                t = lines[-1]
            else:
                t = first
        else:
            t = lines[-1]
    # Strip surrounding quotes/backticks
    t = t.strip().strip("`").strip()
    if (t.startswith('"') and t.endswith('"')) or (t.startswith("'") and t.endswith("'")):
        t = t[1:-1].strip()
    return t


def run_program(code, env):
    """Run code, return (stdout, stderr)."""
    try:
        result = env.python(code)
    except Exception as e:
        return "", str(e)
    return (result.get("stdout") or ""), (result.get("stderr") or "")


def solve(task, env):
    """Answer one task by writing and running small Python programs with verification."""
    candidates = []

    # Attempt 1: write a program
    prompt = (
        "Write a short Python 3 program that solves the task below. "
        "The program must print ONLY the final answer to stdout (no extra text, no explanation, no markdown). "
        "Use the standard library only. Do not read input; the task data is already in the problem. "
        "Be careful with arithmetic, base conversion, probability as reduced fraction, and word lists. "
        "If the task asks for a specific format (fraction, comma-separated list, number), follow it exactly.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with a single ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    if code:
        out, err = run_program(code, env)
        out = out.strip()
        if out and not err:
            return out
        if out and err:
            # Program printed something but warned; still trust stdout if it looks clean
            if not looks_like_reasoning(out):
                return out

    # Attempt 2: ask for a corrected program, showing the previous failure
    if code:
        prompt2 = (
            "The previous program did not produce a clean answer. "
            "Rewrite the Python 3 program to solve the task. Print ONLY the final answer to stdout.\n\n"
            "TASK:\n" + task + "\n\n"
            "PREVIOUS PROGRAM:\n" + code + "\n\n"
            "STDERR/STDOUT:\n" + (err or "") + "\n" + (out or "") + "\n\n"
            "Reply with a single ```python code block containing the fixed program."
        )
    else:
        prompt2 = (
            "Write a short Python 3 program that solves the task below. "
            "Print ONLY the final answer to stdout.\n\n"
            "TASK:\n" + task + "\n\n"
            "Reply with a single ```python code block."
        )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = extract_code(reply2)
    if code2:
        out2, err2 = run_program(code2, env)
        out2 = out2.strip()
        if out2 and not err2:
            return out2
        if out2 and err2 and not looks_like_reasoning(out2):
            return out2

    # Attempt 3: direct answer, cleaned
    reply3 = env.small(
        task + "\n\nReply with ONLY the final answer, nothing else. No explanation.",
        temperature=0.0,
        max_tokens=250,
    )
    ans = clean_answer(reply3)
    if ans:
        return ans

    # Last resort: return whatever we got
    return clean_answer(reply3)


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
