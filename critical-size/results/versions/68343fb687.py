
"""Version 1: pattern-based computation first, then generated Python, then direct model answer."""

FENCE = "`" * 3
import re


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


def safe_eval_hex(expr):
    """Evaluate an arithmetic expression made of hex/dec ints and + - ( )."""
    expr = expr.strip()
    if not expr:
        return None
    if not re.fullmatch(r"[0-9a-fA-FxX+\-()\s^*/%]*", expr):
        return None
    if not re.search(r"0x", expr, re.I):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, bool) or not isinstance(val, int):
        return None
    if val < 0:
        return "-0x%x" % (-val)
    return "0x%x" % val


def pattern_answer(task):
    """Compute answers for common deterministic task shapes directly."""
    t = task.strip()

    # Count of 1 bits in a decimal number
    m = re.search(r"1 bits.*?number\s+(\d+)", t)
    if m:
        return str(bin(int(m.group(1))).count("1"))

    # Letter occurrence count in a quoted text
    m = re.search(
        r'letter\s*["\']([a-zA-Z])["\'].*?(?:text|passage|quote)?\s*:\s*["\'](.*?)["\']',
        t, re.S | re.I,
    )
    if m:
        letter, text = m.group(1), m.group(2)
        return str(text.lower().count(letter.lower()))

    # Hex arithmetic expression
    m = re.search(r"((?:0x[0-9a-fA-F]+|\d+|[+\-()])\s*)+", t)
    if m:
        expr = m.group(0)
        if "0x" in expr.lower() and re.search(r"[+\-()]", expr):
            r = safe_eval_hex(expr)
            if r is not None:
                return r

    # Simple arithmetic wordless expression with plain integers
    m = re.fullmatch(r"[=\s]*(-?\d+(\s*[+\-*x/]\s*-?\d+)+)\s*[?.]*", t)
    if m:
        try:
            val = eval(m.group(1).replace("x", "*"))
            return str(val)
        except Exception:
            pass

    # Last / largest number in a list
    m = re.search(r"largest.*?([\d,\.\s]+)", t, re.I)
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", t)]
    if re.search(r"\blargest\b|\bgreatest\b|\bmaximum\b", t, re.I) and nums:
        v = max(nums)
        return str(int(v)) if v == int(v) else str(v)
    if re.search(r"\bsmallest\b|\bminimum\b", t, re.I) and nums:
        v = min(nums)
        return str(int(v)) if v == int(v) else str(v)
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1. Deterministic patterns computed by hand-written code.
    pa = pattern_answer(task)
    if pa is not None:
        return pa

    # 2. Ask the small model to write a Python program that prints the answer.
    code_prompt = (
        "Write a short Python program (standard library only) that computes the "
        "answer to the following task and prints ONLY the final answer, with no "
        "explanation, no extra words, and no code fences.\n\nTask:\n" + task
    )
    try:
        code = env.small(code_prompt, temperature=0.0, max_tokens=350)
    except Exception:
        code = ""
    if code:
        try:
            out = env.python(code)
            text = (out.get("stdout") or "").strip()
            err = (out.get("stderr") or "").strip()
            if text and not err:
                lines = [l.strip() for l in text.splitlines() if l.strip()]
                if lines:
                    return lines[-1]
        except Exception:
            pass

    # 3. Direct answer from the small model.
    try:
        reply = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0,
            max_tokens=350,
        )
    except Exception:
        reply = pa if pa is not None else ""
    return (reply or "").strip()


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
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method. Prefer general strategies (compute with "
        "env.python when a task is computational, ask env.small to write a program, "
        "fall back to a direct answer) over overfitting to these examples.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n"
        + source
        + "\n\nYOUR SCORE: "
        + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one "
        + FENCE
        + "python code block."
    )
    return extract(env.big(prompt))
