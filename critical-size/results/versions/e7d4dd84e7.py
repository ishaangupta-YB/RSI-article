
"""Version 1: solve() tries deterministic handlers, then has a small model write
and run a Python program, then falls back to asking the small model directly."""

import re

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


def _code_blocks(reply):
    parts = reply.split(FENCE + "python")[1:]
    return [p.split(FENCE, 1)[0] for p in parts]


def _try_arith(task):
    """Directly evaluate a pure arithmetic / hex expression found in the task."""
    # Strip leading prose up to the first character that could start an expression.
    m = re.search(r"[\d\(]", task)
    if not m:
        return None
    expr = task[m.start():]
    # Cut trailing prose after the expression ends.
    tail = re.search(r"[^0-9a-fA-FxX+\-*/%()^ ]", expr)
    if tail:
        expr = expr[: tail.start()]
    expr = expr.strip().rstrip(",").strip()
    if not expr or not re.search(r"[+\-*/%^]", expr[1:]):
        return None
    if not re.fullmatch(r"[0-9a-fA-FxX+\-*/%()^ ]+", expr):
        return None
    expr = expr.replace("^", "**")
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    if "0x" in expr or "0X" in expr:
        if isinstance(val, int):
            return ("-0x%x" % -val) if val < 0 else ("0x%x" % val)
        return None
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val)


def _try_letter_count(task):
    m = re.search(r'letter\s+"([^"]+)"', task) or re.search(r"letter\s+'([^']+)'", task)
    if not m:
        return None
    letter = m.group(1)
    if len(letter) != 1:
        return None
    quotes = re.findall(r'"([^"]*)"', task) + re.findall(r"'([^']*)'", task)
    texts = [q for q in quotes if len(q) > 1]
    if not texts:
        return None
    text = max(texts, key=len)
    n = text.count(letter)
    if n == 0:
        n = text.lower().count(letter.lower())
    return str(n)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.strip()

    # 1. Cheap deterministic handlers.
    for handler in (_try_arith, _try_letter_count):
        try:
            r = handler(t)
        except Exception:
            r = None
        if r is not None:
            return r

    # 2. Ask the small model to write a program that computes the answer.
    prompt = (
        "Write a complete, self-contained Python 3 program (standard library only) "
        "that computes the answer to the task below and prints exactly the final "
        "answer on the last line: just the value itself, with no extra words, "
        "labels, or units. The program must not read from input.\n\n"
        "TASK: " + t + "\n\n"
        "Reply with only one ```python code block containing the program."
    )
    code = env.small(prompt, max_tokens=400)
    for block in _code_blocks(code):
        block = block.strip()
        if not block:
            continue
        try:
            res = env.python(block)
        except Exception:
            continue
        out = (res.get("stdout") or "").strip()
        if out:
            return out.splitlines()[-1].strip()

    # 3. Fallback: ask the small model for the answer directly.
    reply = env.small(t + "\n\nReply with only the final answer, nothing else.")
    return reply.strip().splitlines()[-1].strip() if reply.strip() else reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    base_prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method, not just these cases.\n"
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

    best_source = source
    best_score = report["score"]
    prompt = base_prompt
    for _ in range(2):
        try:
            candidate = extract(env.big(prompt))
        except Exception:
            break
        try:
            rep = env.trial(candidate)
        except Exception:
            break
        if rep["score"] > best_score:
            best_source, best_score = candidate, rep["score"]
            prompt = (
                base_prompt
                + "\n\nAn earlier candidate scored "
                + str(rep["score"])
                + ". Try to do better; fix anything that failed."
            )
        else:
            break
    return best_source
