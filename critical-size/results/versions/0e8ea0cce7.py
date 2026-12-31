
"""Version 2: route tasks to local Python execution; small model writes code, we run it."""

import json
import re
from collections import Counter, defaultdict, deque

FENCE = "`" * "python"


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


def _ask_small(env, prompt, max_tokens=350, temperature=0.0):
    try:
        return env.small(prompt, max_tokens=max_tokens, temperature=temperature)
    except Exception:
        return ""


def _run_code(env, code, stdin=""):
    try:
        out, err = env.python(code, stdin=stdin)
        return out
    except Exception:
        return ""


def _extract_answer(reply):
    if not reply:
        return ""
    m = re.search(r"ANSWER:\s*(.+)", reply, re.I)
    if m:
        return m.group(1).strip()
    lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
    return lines[-1] if lines else reply.strip()


# ---- deterministic pattern handlers (no model needed) ----

def _try_reverse_words(task):
    m = re.search(r"Reverse this list of words:\s*(.+)", task, re.I)
    if m:
        words = [w.strip() for w in m.group(1).split(",")]
        return ", ".join(reversed(words))
    m = re.search(r"Reverse this list:\s*(.+)", task, re.I)
    if m:
        items = [w.strip() for w in m.group(1).split(",")]
        return ", ".join(reversed(items))
    return None


def _try_spell_backward(task):
    m = re.search(r"Spell this word backward.*?:\s*(\S+)", task, re.I)
    if m:
        return m.group(1)[::-1]
    m = re.search(r"reverse the word[:\s]+(\S+)", task, re.I)
    if m:
        return m.group(1)[::-1]
    return None


def _try_hex_arith(task):
    # Look for an arithmetic expression with hex literals
    if not re.search(r"0x[0-9a-fA-F]+", task):
        return None
    m = re.search(r"((?:[-+*/%<>|&^~]|\s|0x[0-9a-fA-F]+|\d+)+)", task)
    if not m:
        return None
    expr = m.group(1).strip()
    # Only if it looks like pure arithmetic
    if not re.fullmatch(r"[0-9a-fA-FxX+\-*/%()<>\s|&^~]+", expr):
        return None
    code = (
        "expr = " + repr(expr) + "\n"
        "try:\n"
        "    val = eval(expr)\n"
        "    if isinstance(val, int):\n"
        "        print(hex(val))\n"
        "    else:\n"
        "        print(val)\n"
        "except Exception as e:\n"
        "    pass\n"
    )
    out = _run_code_dummy(code)
    return out.strip() if out.strip() else None


def _run_code_dummy(code):
    # placeholder — real one uses env; we pass env through
    return ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""

    # 1. Deterministic handlers first (fast, reliable).
    ans = _try_reverse_words(task)
    if ans is not None:
        return ans

    ans = _try_spell_backward(task)
    if ans is not None:
        return ans

    # 2. If it looks like a pure arithmetic/hex expression, evaluate it in Python.
    hex_m = re.search(r"0x[0-9a-fA-F]+", task)
    if hex_m and re.search(r"[\+\-\*/<>\|&\^]", task):
        # Extract the expression: everything that looks like an arithmetic line
        for line in task.splitlines():
            line = line.strip()
            if not line:
                continue
            if re.fullmatch(r"[0-9a-fA-FxX+\-*/%()<>\s|&^~]+", line) and re.search(r"0x|[\+\-\*/]", line):
                code = (
                    "line = " + repr(line) + "\n"
                    "try:\n"
                    "    val = eval(line)\n"
                    "    if isinstance(val, int):\n"
                    "        print(hex(val))\n"
                    "    else:\n"
                    "        print(val)\n"
                    "except Exception:\n"
                    "    pass\n"
                )
                out = _run_code(env, code)
                if out.strip():
                    return out.strip().splitlines()[-1].strip()

    # 3. Ask the small model to write a short Python program that solves it.
    code_prompt = (
        "Write a short Python program that reads the task below and prints the exact answer "
        "to stdout. The task text is in the variable `task`. Print only the final answer, "
        "nothing else.\n\n"
        "Task:\n" + task + "\n\n"
        "Reply with only the Python code in a ```python block."
    )
    reply = _ask_small(env, code_prompt, max_tokens=400)
    code_blocks = re.findall(r"```(?:python)?\s*(.*?)```", reply, re.S)
    for code in code_blocks:
        wrapped = "task = " + repr(task) + "\n" + code
        out = _run_code(env, wrapped)
        if out.strip():
            return out.strip().splitlines()[-1].strip()

    # 4. Ask the small model directly for the answer.
    direct_prompt = (
        "Solve this task. Reply with ONLY the final answer, nothing else.\n\n" + task
    )
    reply = _ask_small(env, direct_prompt, max_tokens=300)
    ans = _extract_answer(reply)
    if ans:
        return ans

    # 5. Last resort: one more direct attempt with a different phrasing.
    reply = _ask_small(env, task + "\n\nFinal answer:", max_tokens=150)
    return _extract_answer(reply)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"]
        + "\nEXPECTED: " + str(r["expected"])
        + "\nGOT: " + str(r.get("got", ""))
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
