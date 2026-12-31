
"""Version 2: richer deterministic handlers + robust model-written programs with repair loop."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull Python code out of a reply: fenced blocks first, else whole reply."""
    parts = reply.split(FENCE + "python")[1:]
    cands = [p.split(FENCE, 1)[0] for p in parts]
    if not cands:
        cands = [reply]
    for c in cands:
        try:
            compile(c, "prog.py", "exec")
            if "print" in c:
                return c
        except (SyntaxError, ValueError):
            continue
    try:
        compile(reply, "prog.py", "exec")
        if "print" in reply:
            return reply
    except (SyntaxError, ValueError):
        pass
    return None


# ---------------- deterministic heuristics ----------------

def heuristic(task):
    t = task.strip()
    # Reverse a comma-separated list of words
    m = re.search(r"[Rr]everse (?:this )?(?:the )?list of words\s*:\s*(.+)", t, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        if words:
            return ", ".join(reversed(words))
    # Count occurrences of a letter in a text
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in (.*)', t, re.S)
    if m:
        letter, rest = m.group(1), m.group(2)
        tm = re.search(r'["\'](.*?)["\']', rest, re.S)
        if tm:
            return str(tm.group(1).count(letter))
    # Base conversion
    m = re.search(r"convert (?:the )?base[- ](\d+) number ([0-9A-Za-z]+) to base[- ](\d+)", t, re.I)
    if m:
        try:
            src, num, dst = int(m.group(1)), m.group(2), int(m.group(3))
            val = int(num, src)
            digits = "0123456789abcdefghijklmnopqrstuvwxyz"
            if dst == 10:
                return str(val)
            neg = val < 0
            val = abs(val)
            out = ""
            while True:
                out = digits[val % dst] + out
                val //= dst
                if val == 0:
                    break
            return ("-" if neg else "") + out
        except Exception:
            pass
    # Pure arithmetic expression in the text
    m = re.search(r"(\d[\d\s]*(?:[+\-*/^][\s]*\(?\s*[\d.]+\s*\)?)+)", t)
    if m:
        expr = m.group(1).replace("^", "**")
        try:
            val = eval(expr, {"__builtins__": {}}, {})
            if isinstance(val, float) and val.is_integer():
                val = int(val)
            return str(val)
        except Exception:
            pass
    return None


# ---------------- code generation ----------------

CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly as it should be written), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code any data from the task into the program. Compute everything in code; never do "
    "arithmetic in your head.\n\nTASK: "
)

CODEGEN2 = (
    "Solve this task step by step in Python. Write a short Python 3 program that hard-codes the "
    "task's data, simulates or computes the reasoning, and prints only the final answer with no "
    "other text. Standard library only.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out:
        return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1] if len(lines) > 1 else lines[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    h = heuristic(task)
    if h is not None:
        return h

    # Ask the small model to write a program, run it, with one repair attempt per prompt style.
    attempts = [
        env.small(CODEGEN + task, temperature=0.0, max_tokens=400,
                  system="You are an expert Python programmer."),
        env.small(CODEGEN2 + task, temperature=0.0, max_tokens=400,
                  system="You are an expert Python programmer."),
    ]
    for code in attempts:
        code = extract_code(code or "")
        if not code:
            continue
        ans = run_program(env, code)
        if ans is not None:
            return ans
        r = env.python(code)
        err = (r.get("stderr") or "program produced no output")[:300]
        fixed = extract_code(env.small(
            CODEGEN + task + "\n\nYour previous program was:\n" + code +
            "\n\nIt failed like this: " + err + "\n\nWrite a corrected program.",
            temperature=0.0, max_tokens=400))
        if fixed:
            ans = run_program(env, fixed)
            if ans is not None:
                return ans

    # Fall back to answering directly, with a tight answer-format instruction.
    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else. "
        "If the answer is a number, give just the number. If it is a word, give just that word.",
        temperature=0.0, max_tokens=200).strip()
    return direct.splitlines()[-1] if direct else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
                        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the "
        "general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and "
        "their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
