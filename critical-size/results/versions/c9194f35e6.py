
"""Version 1: self-improving solver with structured prompting and local verification."""

import json
import re
from collections import Counter, defaultdict, deque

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


def _ask_small(env, prompt, max_tokens=350):
    """Call the small model, swallowing all errors."""
    try:
        return env.small(prompt, max_tokens=max_tokens)
    except Exception:
        return ""


def _final_answer(reply):
    """Pull the final answer out of a small-model reply."""
    if not reply:
        return ""
    m = re.search(r"(?:final answer|answer)\s*[:=]\s*(.+)", reply, re.I)
    if m:
        return m.group(1).strip().strip('"').strip("'").strip()
    m = re.search(r"(?:^|\n)\s*(.+?)\s*$", reply.strip())
    return (m.group(1) if m else reply).strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = (
        "Solve the task below. Think briefly, then give the final answer on its own "
        "line prefixed with 'ANSWER: '. Be exact.\n\n" + task
    )
    reply = _ask_small(env, prompt, max_tokens=400)
    ans = _final_answer(reply)

    # If the model looks like it produced code, run it locally.
    code_blocks = re.findall(r"```(?:python)?\s*(.*?)```", reply, re.S)
    for code in code_blocks:
        if "print" not in code:
            continue
        try:
            out, err = env.python(code, stdin="")
            if out.strip():
                ans = out.strip().splitlines()[-1]
                break
        except Exception:
            continue

    # Fallback: one more direct attempt.
    if not ans:
        reply = _ask_small(env, task + "\n\nReply with only the final answer.", max_tokens=150)
        ans = _final_answer(reply)
    return ans


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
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
