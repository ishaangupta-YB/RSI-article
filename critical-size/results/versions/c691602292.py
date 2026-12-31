
"""Version 2. Better prompting, format detection, and answer extraction."""

import re
import math

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.strip()

    # Detect the required output format from the task text.
    lower = t.lower()
    wants_hex = ("hexadecimal" in lower or "hex value" in lower
                 or "reply only with the final hex" in lower
                 or "reply with the final hexadecimal" in lower)
    wants_word = ("respond only with the word" in lower
                  or "reply only with the word" in lower)

    # Strategy 1: Ask the small model to write a Python program that solves it.
    # This is the most reliable for arithmetic / computation tasks.
    try:
        fmt_hint = ""
        if wants_hex:
            fmt_hint = ("The answer must be a hexadecimal value like 0x72e. "
                        "If negative, use the form -0x3 (not two's complement). "
                        "Print only that hex value.\n\n")
        elif wants_word:
            fmt_hint = "Print only the single word that is the answer.\n\n"
        prog_prompt = (
            "Write a short Python program that computes and prints the answer to "
            "this task. The program must print ONLY the final answer, nothing else. "
            "Do not print explanations.\n\n" + fmt_hint +
            "TASK:\n" + t + "\n\n"
            "Reply with only the Python code in a ```python block."
        )
        reply = env.small(prog_prompt, max_tokens=400)
        code = _extract_code(reply)
        if code:
            res = env.python(code, stdin="")
            out = (res.get("stdout") or "").strip()
            err = res.get("stderr") or ""
            if out and "Traceback" not in err:
                ans = out.splitlines()[-1].strip()
                ans = _format_answer(ans, wants_hex, wants_word)
                if ans:
                    return ans
    except Exception:
        pass

    # Strategy 2: Directly ask the small model for the final answer.
    try:
        fmt_hint = ""
        if wants_hex:
            fmt_hint = ("\nReply with ONLY the hexadecimal value, e.g. 0x72e. "
                        "If negative use -0x3 form. No explanation.")
        elif wants_word:
            fmt_hint = "\nReply with ONLY the single word answer, no explanation."
        direct = env.small(t + fmt_hint + "\n\nReply with only the final answer, no explanation.",
                           max_tokens=350)
        ans = direct.strip()
        if ans:
            salv = _salvage_answer(ans, wants_hex, wants_word)
            if salv:
                return salv
            return ans
    except Exception:
        pass

    return ""


def _format_answer(ans, wants_hex, wants_word):
    """Post-process a raw answer to match the required format."""
    a = ans.strip()
    if not a:
        return None
    if wants_hex:
        return _to_hex(a)
    if wants_word:
        # take first word
        m = re.match(r"[A-Za-z]+", a)
        if m:
            return m.group(0).lower()
    # strip trailing period if not a decimal
    if a.endswith(".") and not re.search(r"\d\.$", a):
        a = a[:-1].strip()
    return a


def _to_hex(a):
    """Convert a numeric string to 0x... hex form."""
    a = a.strip()
    # already hex?
    if re.match(r"^-?0x[0-9a-fA-F]+$", a):
        return "0x" + a.split("x")[1].lower() if not a.startswith("-") else "-" + "0x" + a.split("x")[1].lower()
    # integer?
    try:
        n = int(a, 0)
        if n < 0:
            return "-0x" + format(-n, "x")
        return "0x" + format(n, "x")
    except Exception:
        pass
    try:
        n = int(a)
        if n < 0:
            return "-0x" + format(-n, "x")
        return "0x" + format(n, "x")
    except Exception:
        pass
    return a


def _extract_code(text):
    """Pull a python code block out of text."""
    for fence in (FENCE + "python", FENCE):
        if fence in text:
            try:
                after = text.split(fence, 1)[1]
                code = after.split(FENCE, 1)[0]
                compile(code, "<x>", "exec")
                return code
            except Exception:
                continue
    try:
        compile(text, "<x>", "exec")
        if "print" in text:
            return text
    except Exception:
        pass
    return None


def _salvage_answer(text, wants_hex=False, wants_word=False):
    """Try to pull a clean final answer out of a noisy reply."""
    t = text.strip()
    if not t:
        return None
    for p in ("answer:", "final answer:", "the answer is", "result:", "output:"):
        if t.lower().startswith(p):
            t = t[len(p):].strip()
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if lines:
        first = lines[0]
        if wants_hex:
            return _to_hex(first)
        if wants_word:
            m = re.match(r"[A-Za-z]+", first)
            if m:
                return m.group(0).lower()
        if first.endswith(".") and not re.search(r"\d\.$", first):
            first = first[:-1].strip()
        if first:
            return first
    return None


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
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
