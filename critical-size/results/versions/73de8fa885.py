
"""Version 1: solve() asks the small model to write a Python program that
computes the answer, runs it, and returns its output, with retries and
direct-answer fallbacks. improve() rewrites this file using failure cases."""

FENCE = "`" * 3

SYSTEM = (
    "You write short Python programs that compute answers. "
    "Reply with a single python code block and nothing else."
)

PROMPT_TMPL = (
    "Write a Python 3 program (standard library only) that reads no input, computes the "
    "answer to the task below, and prints ONLY the final answer on one line, formatted "
    "exactly as the task requests.\n"
    "Rules:\n"
    "- Compute, don't guess. Do the arithmetic in code.\n"
    "- If it asks for a fraction, print it as a reduced fraction like 3/7 (use fractions.Fraction).\n"
    "- If it asks for a word or string transformation, do it with string operations.\n"
    "- Print the answer and nothing else. No explanation, no labels, no units unless asked.\n\n"
    "TASK: {task}\n"
)


def extract_code(reply):
    """Return the best-looking code block from a reply."""
    blocks = []
    if FENCE + "python" in reply:
        for part in reply.split(FENCE + "python")[1:]:
            blocks.append(part.split(FENCE, 1)[0])
    elif FENCE in reply:
        for part in reply.split(FENCE)[1::2]:
            blocks.append(part)
    blocks.append(reply)  # whole reply as last resort
    # prefer blocks that compile and print
    best = None
    for b in blocks:
        b = b.strip()
        if not b:
            continue
        try:
            compile(b, "gen.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "print" in b:
            return b
        best = best or b
    return best if best is not None else reply.strip()


def run_code(env, code):
    try:
        r = env.python(code)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    return out if out else None


def last_line(text):
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else text.strip()


def solve(task, env):
    """Answer one task: generate code with the small model, run it, retry, fallback."""
    prompt = PROMPT_TMPL.format(task=task)
    small_calls = 0
    py_calls = 0

    # Up to 2 attempts at the code-generation route.
    for attempt in range(2):
        if small_calls >= 3 or py_calls >= 5:
            break
        reply = env.small(prompt, temperature=0.0 if attempt == 0 else 0.4, system=SYSTEM)
        small_calls += 1
        code = extract_code(reply)
        if py_calls >= 6:
            break
        result = run_code(env, code)
        py_calls += 1
        if result is not None:
            return last_line(result)

    # Fallback: ask the small model directly for the answer.
    if small_calls < 3:
        reply = env.small(
            task + "\n\nReply with only the final answer, exactly as requested, nothing else.",
            temperature=0.0,
        )
        small_calls += 1
        text = reply.strip()
        if text:
            return last_line(text)

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        + ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong
    )
    history = report.get("history") or []
    hist = "\n".join(
        "attempt " + str(i) + ": score " + str(h.get("score", "?")) +
        (" (accepted)" if h.get("accepted") else "")
        for i, h in enumerate(history)
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Keep the general strategy: solve() asks the small model to write a Python program that computes the answer, runs it with env.python, and returns its stdout. Fix any bugs you see and improve robustness (prompting, code extraction, retries, answer formatting, fallbacks). Do not exceed 3 env.small calls or 6 env.python calls per task.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n"
        + ("\nPREVIOUS ATTEMPTS:\n" + hist + "\n" if hist else "")
        + "\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    block = extract_block(reply)
    return block if block is not None else source


def extract_block(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE + "py")[1:]
    if not parts:
        return None
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]
