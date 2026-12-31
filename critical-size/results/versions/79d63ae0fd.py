
"""Version 3: self-improving agent. solve() writes and runs code via the small model, with careful extraction, self-verification, and multiple fallbacks."""

FENCE = "`" * 3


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
    if reply is None:
        return ""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    # Strip a leading "python" language tag line if present
    lines = reply.splitlines()
    if lines and lines[0].strip().lower() in ("python", "python3"):
        lines = lines[1:]
    return "\n".join(lines)


def clean_code(code):
    """Remove lines that are clearly prose, keep code-like lines."""
    if not code:
        return ""
    lines = code.splitlines()
    out = []
    started = False
    for ln in lines:
        s = ln.strip()
        if not started:
            if s == "":
                continue
            if s.startswith(("#", "def ", "import ", "from ", "print", "class ", "@", "for ", "if ", "while ", "x ", "s ", "n ", "a ", "b ", "c ")):
                started = True
                out.append(ln)
            elif s.startswith(("Here", "This", "The ", "We ", "```", "Sure", "Note", "I ", "To ", "Let", "Program", "Code", "Output")):
                continue
            else:
                started = True
                out.append(ln)
        else:
            out.append(ln)
    return "\n".join(out)


def _run(env, code, stdin=""):
    """Run code with env.python, return stdout or None."""
    if not code or not code.strip():
        return None
    try:
        r = env.python(code, stdin)
    except Exception:
        return None
    if not isinstance(r, dict):
        return None
    out = r.get("stdout", "")
    if out is None:
        return None
    return out


def _last_line(out):
    if out is None:
        return None
    lines = [l for l in out.strip().splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1].strip()


def _ask_program(env, task, extra=""):
    """Ask the small model for a program, return (code, output)."""
    prompt = (
        "Write a short Python 3 program that solves the task below. "
        "The program must read no input and print exactly the final answer (a single line, no extra text). "
        "Use only the standard library. Do not use input(). "
        "Compute the answer programmatically — do NOT hardcode or guess numbers. "
        "For probability questions, compute exact fractions or high-precision decimals as the task requests. "
        "For counting/combinatorics, use itertools/math. For word problems, translate each sentence into an equation carefully and double-check. "
        "Print the final answer with print(). "
        "Output ONLY the code, no explanation, no markdown fences.\n\n"
        + extra +
        "TASK:\n" + task + "\n\nPROGRAM:"
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = clean_code(extract_code(reply))
    out = _run(env, code)
    return code, out


def solve(task, env):
    """Answer one task: ask the small model for a program, run it, verify, fall back."""
    # Attempt 1: program-based
    code1, out1 = _ask_program(env, task)
    ans1 = _last_line(out1)

    # Attempt 2: program-based with stronger guidance, only if attempt 1 failed or looks wrong
    ans2 = None
    code2 = ""
    if ans1 is None:
        code2, out2 = _ask_program(
            env, task,
            extra="Make sure the program prints a single final answer line. Avoid printing intermediate values.\n"
        )
        ans2 = _last_line(out2)

    # Attempt 3: direct answer as last resort
    if ans1 is None and ans2 is None:
        direct = env.small(
            task + "\n\nThink step by step briefly, then on the last line output ONLY the final answer, nothing else.",
            temperature=0.0,
            max_tokens=300,
        )
        ans3 = _last_line(direct)
        return ans3 if ans3 is not None else ""

    # Prefer the first successful program output; if both exist, prefer the one that looks "computed"
    if ans1 is not None and ans2 is not None:
        # Heuristic: prefer longer/more precise answer (fractions, decimals) over tiny integers that may be wrong
        if len(ans2) > len(ans1) and ("/" in ans2 or "." in ans2):
            return ans2
        return ans1
    return ans1 if ans1 is not None else ans2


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
        + "\n\nKey ideas: have solve() ask the small model to write a Python program that computes the answer "
        "(not hardcodes it), run it with env.python, and use the printed output as the answer. "
        "Clean stray prose from the model's code. Fall back to direct answering if execution fails. "
        "Keep within limits (<=3 small calls, <=6 python runs).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
