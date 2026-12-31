
"""Version 2. More robust solve(): better prompting, code extraction, error-feedback retry, and answer formatting."""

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
    """Extract a Python snippet from a small-model reply."""
    for tag in ("python", ""):
        fence = FENCE + tag
        if fence in reply:
            chunks = reply.split(fence)[1:]
            for c in chunks:
                code = c.split(FENCE, 1)[0].strip()
                try:
                    compile(code, "snippet.py", "exec")
                    return code
                except (SyntaxError, ValueError):
                    continue
    code = reply.strip()
    try:
        compile(code, "snippet.py", "exec")
        return code
    except (SyntaxError, ValueError):
        return None


def tidy(answer, task):
    """Light formatting fixes based on what the task asked for."""
    t = task.lower()
    a = answer.strip()
    if "hex" in t or "0x" in t:
        if a.startswith("-"):
            sign, body = "-", a[1:]
        else:
            sign, body = "", a
        if body and not body.lower().startswith("0x") and all(c in "0123456789abcdefABCDEF" for c in body):
            a = sign + "0x" + body
    if "\n" in a:
        a = a.splitlines()[-1].strip()
    return a


def solve(task, env):
    """Ask the small model to write a program that computes the answer; run it; retry on failure."""
    prompt = (
        "Write a complete Python 3 program (standard library only) that computes the answer to this task:\n\n"
        + task.strip()
        + "\n\nRules:\n"
        "- Compute everything in code; never hardcode the answer.\n"
        "- Use exact arithmetic where possible: fractions.Fraction for probabilities/ratios, integers for counts.\n"
        "- Print exactly one line: the final answer only, formatted exactly as the task asks\n"
        "  (include prefixes like 0x for hex, use reduced fractions like 3349/13440 for probability, no units unless asked).\n"
        "- Keep it short and fast.\n"
        "Reply with the code in a ```python block."
    )
    last_err = None
    for attempt in range(2):
        reply = env.small(prompt if attempt == 0 else
                          "Fix this program for the task. Error was: " + str(last_err) +
                          "\nTask: " + task + "\nProgram:\n" + (code or "") + "\nReply with corrected code in a ```python block.",
                          temperature=0.0)
        code = extract_code(reply)
        if code is None:
            continue
        try:
            result = env.python(code)
        except Exception as e:
            last_err = repr(e)
            continue
        out = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
        if out:
            return tidy(out, task)
        last_err = err or "no output printed"
    # Fallback: direct answer from the small model (3rd and final small call)
    try:
        reply = env.small(task.strip() + "\n\nReply with only the final answer, formatted exactly as requested.",
                          temperature=0.0)
        return tidy(reply.strip(), task)
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy hints: keep the generate-program-then-execute loop; make the prompt demand exact arithmetic "
        "(fractions.Fraction, integers) and exact output formatting (0x prefixes, reduced fractions, no units unless asked); "
        "retry once with the error message when the program fails; use the last small call as a direct-answer fallback; "
        "never exceed 3 env.small or 6 env.python calls.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
