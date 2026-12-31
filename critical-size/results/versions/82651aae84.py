
"""Version 2: robust answer extraction, heavy env.python use, better prompting."""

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


def _ask_small(env, prompt, max_tokens=350, system=None):
    try:
        return env.small(prompt, max_tokens=max_tokens, system=system)
    except Exception:
        try:
            return env.small(prompt, max_tokens=max_tokens)
        except Exception:
            return ""


def _run_python(env, code, stdin=""):
    try:
        out, err = env.python(code, stdin=stdin)
        return out
    except Exception:
        return ""


def _extract_answer(reply):
    """Aggressively pull an answer out of a small-model reply."""
    if not reply:
        return ""
    reply = reply.strip()
    # Prefer ANSWER: lines
    m = re.search(r"ANSWER\s*:\s*(.+)", reply, re.I)
    if m:
        return m.group(1).strip().strip('"').strip("'").strip()
    m = re.search(r"(?:final answer|answer)\s*[:=]\s*(.+)", reply, re.I)
    if m:
        return m.group(1).strip().strip('"').strip("'").strip()
    # Last non-empty line that isn't prose
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        last = lines[-1]
        # Strip common prefixes
        for pat in [r"^ANSWER\s*:\s*", r"^Answer\s*:\s*", r"^Result\s*:\s*", r"^=\s*"]:
            last = re.sub(pat, "", last, flags=re.I)
        return last.strip()
    return reply.strip()


def _looks_like_number(s):
    s = s.strip()
    if not s:
        return False
    try:
        int(s)
        return True
    except ValueError:
        pass
    try:
        float(s)
        return True
    except ValueError:
        pass
    if re.fullmatch(r"-?0x[0-9a-fA-F]+", s):
        return True
    if re.fullmatch(r"-?\d+", s):
        return True
    return False


def _solve_computational(task, env):
    """Try to solve computational tasks by writing Python code."""
    # Ask the small model to write a program
    prompt = (
        "Write a Python 3 program that reads the task below and prints the answer "
        "to stdout. Only use the standard library. The program must print ONLY the "
        "answer, nothing else.\n\nTASK:\n" + task +
        "\n\nReply with the program in a ```python code block."
    )
    reply = _ask_small(env, prompt, max_tokens=400)
    m = re.search(r"```(?:python)?\s*(.*?)```", reply, re.S)
    if m:
        code = m.group(1)
        out = _run_python(env, code)
        if out.strip():
            return out.strip().splitlines()[-1].strip()
    return ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Direct computation for obviously computational tasks
    # Try writing a program first if the task looks computational
    computational_hints = [
        "convert", "base", "swap", "string", "hex", "binary", "decimal",
        "calculate", "compute", "sum", "product", "factorial", "fibonacci",
        "prime", "reverse", "backward", "encode", "decode", "hash",
        "minimum", "maximum", "count", "number of", "bit", ">>", "<<",
        "0x", "alternating", "spell",
    ]
    is_comp = any(h in task.lower() for h in computational_hints)

    if is_comp:
        ans = _solve_computational(task, env)
        if ans and _looks_like_number(ans):
            return ans
        if ans and len(ans) < 100:
            # Might be a word answer
            return ans

    # Strategy 2: Ask the small model directly
    prompt = (
        "Solve the task below. Think step by step briefly, then give the final "
        "answer on its own line prefixed with 'ANSWER: '. Be exact and concise.\n\n"
        + task
    )
    reply = _ask_small(env, prompt, max_tokens=400)
    ans = _extract_answer(reply)

    # If the reply contained code, try running it
    if not ans or (not _looks_like_number(ans) and len(ans) > 50):
        code_blocks = re.findall(r"```(?:python)?\s*(.*?)```", reply, re.S)
        for code in code_blocks:
            if "print" in code:
                out = _run_python(env, code)
                if out.strip():
                    ans = out.strip().splitlines()[-1].strip()
                    break

    # Strategy 3: Fallback - one more direct attempt
    if not ans:
        reply = _ask_small(
            env,
            task + "\n\nReply with only the final answer, nothing else.",
            max_tokens=150,
        )
        ans = _extract_answer(reply)

    return ans


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    errors = [r for r in report["results"] if r.get("error")][:3]
    err_cases = "\n\n".join(
        "TASK: " + r["task"] + "\nERROR: " + str(r["error"]) for r in errors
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
        + (("\n\nERRORS:\n" + err_cases) if err_cases else "")
        + "\n\nKEY LESSONS: The small model is bad at arithmetic and long outputs. "
        "Always try to write and run Python code via env.python for computational tasks. "
        "Extract answers robustly - look for ANSWER: prefix, last line, etc. "
        "Strip whitespace and quotes. Handle hex, base conversion, string reversal "
        "deterministically when possible.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
