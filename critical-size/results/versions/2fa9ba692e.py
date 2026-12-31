
"""Version 2: Better prompting, format detection, validation, and fallback strategies."""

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


def extract_code(reply):
    """Extract a runnable code snippet from a reply, preferring python-fenced blocks."""
    for tag in ("python", "py", ""):
        parts = reply.split(FENCE + tag)[1:] if tag else [reply]
        if tag and not parts:
            continue
        for p in parts:
            b = p.split(FENCE, 1)[0] if tag else p
            b = b.strip()
            if not b:
                continue
            lines = b.split("\n")
            for cand in ("\n".join(lines), b):
                try:
                    compile(cand, "<snippet>", "exec")
                    return cand
                except (SyntaxError, ValueError):
                    continue
    parts = reply.split(FENCE)[1:]
    for p in parts:
        b = p.split("\n", 1)[1] if "\n" in p else p
        try:
            compile(b, "<snippet>", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return None


def run_code(code, env, stdin=""):
    """Run code, return stdout or None on failure."""
    try:
        res = env.python(code, stdin=stdin)
        out = res.get("stdout", "")
        err = res.get("stderr", "")
        if out.strip():
            return out.strip()
        if err.strip():
            return None
        return out.strip()
    except Exception:
        return None


def last_line(out):
    lines = [l for l in out.split("\n") if l.strip()]
    return lines[-1].strip() if lines else ""


def detect_format(task):
    """Guess what format the answer should be in."""
    t = task.lower()
    fmt = {}
    if "hex" in t or "0x" in task:
        fmt["hex"] = True
    if "fraction" in t or "/" in task.split("\n")[-1]:
        fmt["fraction"] = True
    if "comma-separated" in t:
        fmt["comma"] = True
    if "negative" in t:
        fmt["negative"] = True
    return fmt


def format_answer(ans, fmt, task):
    """Post-process an answer to match expected format."""
    if not ans:
        return ans
    ans = ans.strip()
    if fmt.get("hex"):
        # try to convert to hex form 0x...
        try:
            v = int(ans, 0)
            return hex(v)
        except ValueError:
            # maybe already hex without 0x
            try:
                v = int(ans, 16)
                return hex(v)
            except ValueError:
                pass
    if fmt.get("fraction") and ans and "/" not in ans:
        try:
            from fractions import Fraction
            f = Fraction(ans).limit_denominator(10000)
            if f.denominator != 1:
                return f"{f.numerator}/{f.denominator}"
        except Exception:
            pass
    return ans


def solve(task, env):
    """Answer one task by writing and running Python code, with format awareness."""
    fmt = detect_format(task)
    attempts = []

    # Attempt 1: full program, with format hint.
    format_hint = ""
    if fmt.get("hex"):
        format_hint = " The final answer must be in hexadecimal form like 0x1a2b."
    if fmt.get("fraction"):
        format_hint = " The final answer must be a reduced fraction like 3/4 (if not an integer)."
    if fmt.get("comma"):
        format_hint = " The final answer must be a comma-separated list with a space after each comma."

    prompt1 = (
        task.strip()
        + "\n\nWrite a complete Python 3 program that reads nothing (all values are hard-coded above) "
        + "and prints ONLY the final answer to stdout, with no extra text. "
        + "Use print() at the end. Standard library only." + format_hint
    )
    reply1 = env.small(prompt1, max_tokens=400)
    code1 = extract_code(reply1)
    if code1:
        out = run_code(code1, env)
        if out:
            ans = last_line(out)
            if ans:
                ans = format_answer(ans, fmt, task)
                attempts.append(ans)
                if len(ans) <= 300 and "\n" not in ans:
                    return ans

    # Attempt 2: one-liner expression.
    prompt2 = (
        task.strip()
        + "\n\nWrite a short Python snippet (no input) that computes and prints the final answer. "
        + "Print only the answer." + format_hint
    )
    reply2 = env.small(prompt2, max_tokens=400)
    code2 = extract_code(reply2)
    if code2:
        out = run_code(code2, env)
        if out:
            ans = last_line(out)
            if ans:
                ans = format_answer(ans, fmt, task)
                attempts.append(ans)
                if len(ans) <= 300 and "\n" not in ans:
                    return ans

    # Attempt 3: direct answer from model.
    if attempts:
        return attempts[0]
    direct = env.small(task + "\n\nReply with only the final answer.", max_tokens=400)
    return format_answer(last_line(direct) or direct.strip(), fmt, task)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"]
        + "\nEXPECTED: " + str(r["expected"])
        + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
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
