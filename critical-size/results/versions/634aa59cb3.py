
"""Version 1: solve() generates and runs Python code to compute answers, with
direct-answer and built-in heuristics as fallbacks."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def _reverse_word(task):
    m = re.search(r":\s*([A-Za-z]+)\s*$", task.strip())
    if m:
        return m.group(1)[::-1]
    words = re.findall(r"[A-Za-z]+", task)
    if words:
        return words[-1][::-1]
    return None


def _clean_output(text):
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if not lines:
        return None
    ans = lines[-1]
    ans = re.sub(r"^(answer|result|final answer)\s*[:=]\s*", "", ans, flags=re.I).strip()
    ans = ans.strip("`*_. ")
    return ans or None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    low = task.lower()

    # Built-in heuristic: spell a word backward.
    if "backward" in low and "spell" in low:
        r = _reverse_word(task)
        if r is not None:
            return r

    # Ask the small model to write a program that computes the answer.
    code = None
    try:
        code = env.small(
            "Write a complete Python 3 program (standard library only) that computes "
            "the answer to the following task and prints ONLY the final answer with "
            "print(). No input(), no explanation, no code fences.\n\nTASK: " + task,
            temperature=0.0, max_tokens=400,
        )
    except Exception:
        code = None

    if code:
        # Strip fences if the model added them anyway.
        if FENCE in code:
            parts = code.split(FENCE)
            code = max(parts, key=len)
        if code.strip():
            try:
                out = env.python(code)
                ans = _clean_output(out.get("stdout", ""))
                if ans is not None:
                    return ans
            except Exception:
                pass

    # Fallback 1: ask the small model to answer directly.
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0, max_tokens=400,
        )
        ans = _clean_output(direct)
        if ans is not None:
            return ans
    except Exception:
        pass

    # Fallback 2: last attempt at direct code execution with a simpler prompt.
    try:
        code2 = env.small(
            "Print the answer to this task using Python. Task: " + task,
            temperature=0.0, max_tokens=400,
        )
        if code2.strip():
            out = env.python(code2)
            ans = _clean_output(out.get("stdout", ""))
            if ans is not None:
                return ans
    except Exception:
        pass

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "solve() may use env.small (weak model, max 3 calls, bad at arithmetic/spelling), env.python "
        "(run generated code, max 6 calls), and its own Python code for deterministic heuristics.\n"
        "A good general method: have env.small write a Python program that computes the answer, run it with "
        "env.python, and use its printed output; fall back to direct answers or built-in heuristics when that fails.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
