
"""Version 1: solve() combines a written Python program with direct model answers."""

FENCE = "`" * 3

import re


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


PROGRAM_PROMPT = (
    "Write a short Python 3 program (standard library only, no input()) that solves this task "
    "and prints exactly the final answer as the last line of its output, in the exact format the "
    "task requests, with no explanation.\n\nTask: {task}\n\n"
    "The program must compute the answer; it may hardcode data taken from the task (numbers, "
    "lists, cipher text, etc.). Reply with only one " + FENCE + "python code block."
)


def get_code(reply):
    """Pull a runnable program out of a model reply."""
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", reply, re.S)
    for b in blocks + [reply]:
        b = b.strip()
        try:
            compile(b, "prog.py", "exec")
            return b
        except Exception:
            continue
    return None


def run_program(task, env):
    """Ask the small model for a program, run it, return its last output line."""
    try:
        code = get_code(env.small(PROGRAM_PROMPT.format(task=task), max_tokens=400))
        if not code:
            return None
        r = env.python(code)
        if r.get("stderr"):
            return None
        lines = [l.strip() for l in r.get("stdout", "").splitlines() if l.strip()]
        if not lines:
            return None
        return lines[-1].strip().strip("'\"")
    except Exception:
        return None


def direct_answer(task, env):
    """Ask the small model to reason and give a final answer."""
    try:
        reply = env.small(
            task + "\n\nThink briefly step by step, then end with a line of the form "
            "ANSWER: <final answer> and nothing after it.",
            max_tokens=400,
        )
        m = re.findall(r"ANSWER:\s*(.+)", reply)
        if m:
            return m[-1].strip()
        lines = [l.strip() for l in reply.splitlines() if l.strip()]
        return lines[-1] if lines else None
    except Exception:
        return None


def caesar_candidates(text):
    out = []
    for s in range(26):
        dec = []
        for ch in text:
            if ch.isalpha():
                base = ord("A") if ch.isupper() else ord("a")
                dec.append(chr((ord(ch) - base - s) % 26 + base))
            else:
                dec.append(ch)
        out.append("".join(dec))
    return out


STRONG_SIGNALS = (
    "0x", "hex", "legs", "in total", "total", "sum", "product", "calculate", "comput",
    "decrypt", "cipher", "multiply", "add", "subtract", "divide", "percent", "average",
    "probability", "how much", "how many years", "arithmetic",
)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    low = task.lower()

    # Special case: Caesar cipher - brute force all shifts, let the model pick the English one.
    if "caesar" in low:
        try:
            matches = re.findall(r"(?:[A-Z]{1,12}\s+){1,}[A-Z]{1,12}[.?!]?", task)
            matches = [m.strip(" .?!") for m in matches]
            matches = [m for m in matches if len(m.replace(" ", "")) >= 3 and m.upper() != m or m.isupper()]
            if matches:
                cipher = max(matches, key=lambda m: len(m))
                cands = caesar_candidates(cipher)
                listing = "\n".join("%d: %s" % (i, c) for i, c in enumerate(cands))
                pick = env.small(
                    "Exactly one of the following decryptions of a Caesar cipher is correct "
                    "English. Reply with only the correct decrypted text.\n\n" + listing,
                    max_tokens=400,
                )
                pick = pick.strip().strip("'\"")
                if pick:
                    return pick
        except Exception:
            pass  # fall through to the general path

    prog_out = run_program(task, env)
    ans = direct_answer(task, env)

    computational = any(s in low for s in STRONG_SIGNALS) or re.search(r"\d+\s*[+\-*/x*]\s*\d+", task)
    if prog_out is not None and computational:
        return prog_out
    if ans:
        return ans
    return prog_out or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    history = "\n".join(
        "attempt score: " + str(h.get("score", "?")) for h in report.get("history", [])
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Constraints solve() must respect: at most 3 env.small calls per task (max 400 tokens each), at most 6 env.python runs per task. "
        "env.small is weak at arithmetic and spelling but decent at writing short Python programs, so prefer having it write a program and running it for anything computational.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n"
        + ("PREVIOUS ATTEMPT SCORES:\n" + history + "\n" if history else "")
        + "\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
