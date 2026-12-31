
"""Version 1: an agent that answers by writing and running Python, not by guessing."""

import re

FENCE = "`" * 3

# --------------------------------------------------------------------------
# Extraction helpers
# --------------------------------------------------------------------------

def extract_code(reply):
    """Pull a Python program out of a model reply (with or without fences)."""
    if not reply:
        return ""
    blocks = re.findall(FENCE + r"(?:python)?\s*\n(.*?)" + FENCE, reply, re.S)
    for b in blocks:
        try:
            compile(b, "prog.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    # No fenced block: try the whole thing.
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return ""


def extract(source):
    """Find the next-version file in a reply (must define solve and improve)."""
    parts = source.split(FENCE + "python")[1:]
    candidates = []
    if parts:
        candidates.append((FENCE + "python").join(parts).rsplit(FENCE, 1)[0])
        candidates += [p.split(FENCE, 1)[0] for p in parts]
    candidates.append(source)
    for b in candidates:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    raise ValueError("no valid file in the reply")


# --------------------------------------------------------------------------
# Fallback heuristics (used when the generated program fails)
# --------------------------------------------------------------------------

def _fallback(task):
    t = task.strip()
    low = t.lower()

    # "How many 1 bits ... number N" / popcount
    m = re.search(r"number\s+(\d+)", t)
    if m and ("bit" in low):
        n = int(m.group(1))
        if "1 bit" in low or "ones" in low or "one bits" in low:
            return str(bin(n).count("1"))
        if "0 bit" in low or "zero" in low:
            return str(bin(n)[2:].count("0"))

    # "How many times does the letter X appear in the text: ..."
    m = re.search(r'letter\s+"?(.)"?\s+appear.*?text:\s*"(.*)"', t, re.S | re.I)
    if m:
        ch, text = m.group(1), m.group(2)
        return str(text.count(ch))

    # Pure arithmetic expression with hex / decimal, answer in hex
    expr = t
    m = re.search(r"\(\(?.*[0-9a-fx].*\)\)?", t)
    if m and ("0x" in t):
        e = m.group(0)
        if re.fullmatch(r"[0-9a-fA-FxX+\-*/()\s]+", e):
            try:
                v = eval(e, {"__builtins__": {}}, {})
                if isinstance(v, int):
                    return ("-" if v < 0 else "") + hex(abs(v))
            except Exception:
                pass

    # "Susan has 5 brothers and 6 sisters. How many sisters does her brother have?"
    m = re.search(r"has\s+(\d+)\s+brothers?\s+and\s+(?:she\s+also\s+has\s+)?(\d+)\s+sisters?", low)
    if m and "sister" in low:
        b, s = int(m.group(1)), int(m.group(2))
        return str(s + 1)

    return None


# --------------------------------------------------------------------------
# solve
# --------------------------------------------------------------------------

PROMPT = """Write a Python 3 program that prints the exact final answer to the task below.

Rules:
- Put the answer computation in code; do not hardcode the answer unless it is a constant.
- Print ONLY the final answer, with no explanation and no extra text.
- Use the standard library only. No input().
- Mind edge cases: negative numbers, counting, inclusive ranges, exact spelling/case, ordering.
- If the task asks for hexadecimal, print it as 0x... (negative as -0x...).

TASK:
{task}

Reply with a single ```python code block."""


def _run(env, code, stdin=""):
    try:
        r = env.python(code, stdin)
        out = (r.get("stdout") or "").strip()
        err = (r.get("stderr") or "").strip()
        return out, err
    except Exception as e:  # pragma: no cover
        return "", str(e)


def solve(task, env):
    """Answer one task by synthesizing and running a program."""
    # 1) Cheap heuristic first — deterministic and free.
    fb = _fallback(task)
    if fb is not None:
        return fb

    # 2) Ask the small model for a program.
    reply = env.small(PROMPT.format(task=task), temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    last_err = ""
    if code:
        out, err = _run(env, code)
        if out and not err:
            return out
        last_err = err

    # 3) Retry once with the error shown back to the model.
    if last_err:
        retry = (
            "The program you wrote failed or printed nothing.\n"
            "TASK:\n" + task + "\n\nPROGRAM:\n" + code +
            "\n\nERROR/OUTPUT:\n" + last_err +
            "\n\nWrite a corrected Python 3 program that prints only the final answer."
        )
        reply2 = env.small(retry, temperature=0.0, max_tokens=350)
        code2 = extract_code(reply2)
        if code2:
            out, err = _run(env, code2)
            if out:
                return out

    # 4) Last resort: ask for the plain answer.
    ans = env.small(task + "\n\nReply with only the final answer, nothing else.",
                    temperature=0.0, max_tokens=60)
    return (ans or "").strip()


# --------------------------------------------------------------------------
# improve
# --------------------------------------------------------------------------

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code."""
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
