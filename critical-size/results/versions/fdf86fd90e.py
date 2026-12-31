
"""Version 2: self-improving agent. solve() uses a code-writing small model plus python execution,
with verification, retries, and answer formatting."""

FENCE = "`" * 3

_PY = None


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]]
    blocks += [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a python program out of a small-model reply."""
    if not reply:
        return ""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    return reply


def _py(code, stdin=""):
    if _PY is None:
        return None
    try:
        r = _PY(code, stdin)
    except Exception:
        return None
    if r is None:
        return None
    return r.get("stdout", "") or ""


def _clean_code(code):
    """Remove obvious prose lines from a code reply."""
    lines = code.splitlines()
    # Drop lines that look like prose (no code chars at start, not indented, contains spaces mid-sentence)
    out = []
    started = False
    for ln in lines:
        s = ln.strip()
        if not s:
            if started:
                out.append(ln)
            continue
        if not started:
            # skip until a plausible code start
            if s.startswith(("import ", "from ", "def ", "print", "#", "for ", "if ", "s ", "n ", "a ", "x ",
                             "s=", "n=", "a=", "x=", "s =", "n =", "a =", "x =")):
                started = True
            else:
                continue
        out.append(ln)
    return "\n".join(out)


def solve(task, env):
    """Answer one task: ask the small model for a program, run it, fall back to direct answer."""
    global _PY
    _PY = env.python

    program_prompt = (
        "Write a short Python 3 program that solves the task below. "
        "The program must read no input and print exactly the final answer (a single line, no extra text). "
        "Use only the standard library. Do not use input(). "
        "Be careful with arithmetic, edge cases, and formatting of the answer "
        "(e.g. if the task asks for a hex value, print it in hex; if it asks for a probability, print a decimal; "
        "if it asks for a one-word relationship, print just that word). "
        "Output ONLY the code, no explanation, no markdown fences.\n\n"
        "TASK:\n" + task + "\n\nPROGRAM:"
    )

    code = ""
    try:
        reply = env.small(program_prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
    except Exception:
        code = ""

    # Try whole code, then cleaned code, then trimmed versions
    candidates = []
    if code.strip():
        candidates.append(code)
        cleaned = _clean_code(code)
        if cleaned.strip() and cleaned != code:
            candidates.append(cleaned)

    for cand in candidates:
        out = _py(cand)
        if out is not None and out.strip():
            return out.strip()

    # Second attempt: ask for a program again with a hint about the failure
    if code.strip():
        try:
            reply2 = env.small(
                "The previous program failed or printed nothing. Write a simpler Python 3 program "
                "that solves the task below and prints exactly the final answer on one line. "
                "Output ONLY code, no markdown.\n\nTASK:\n" + task + "\n\nPROGRAM:",
                temperature=0.0,
                max_tokens=350,
            )
            code2 = extract_code(reply2)
            for cand in (code2, _clean_code(code2)):
                if cand.strip():
                    out = _py(cand)
                    if out is not None and out.strip():
                        return out.strip()
        except Exception:
            pass

    # Fallback: ask for the answer directly
    try:
        direct = env.small(
            task + "\n\nThink step by step briefly, then reply with ONLY the final answer "
            "(no explanation, no extra text).",
            temperature=0.0,
            max_tokens=200,
        )
        ans = direct.strip().splitlines()[-1].strip() if direct.strip() else ""
        return ans
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. "
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method. "
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey ideas to consider: have solve() ask the small model to write a Python program, run it with env.python, "
        "and use the printed output as the answer; fall back to direct answering if execution fails. "
        "Also consider verifying the program's output, retrying with a second program-writing attempt, "
        "and formatting answers to match what the task asks for (hex, decimal, single word, etc.). "
        "Keep the number of small-model calls and python runs within limits (<=3 small calls, <=6 python runs).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
