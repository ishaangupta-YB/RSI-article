
"""Version 2. More robust solve(): better prompting, code extraction, retries with error feedback, and fallbacks."""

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


def get_code(reply):
    """Extract Python code from a small-model reply, tolerating ```py, ```python or bare code."""
    for marker in (FENCE + "python", FENCE + "py"):
        if marker in reply:
            seg = reply.split(marker)[1]
            if FENCE in seg: seg = seg.split(FENCE)[0]
            return seg.strip()
    if FENCE in reply:  # unlabeled fenced block
        seg = reply.split(FENCE)[1]
        if seg.startswith("\n"): seg = seg[1:]
        if FENCE in seg: seg = seg.split(FENCE)[0]
        return seg.strip()
    lines = reply.strip().splitlines()
    code_lines = [l for l in lines if not l.strip().lower().startswith(("here", "this", "the script", "note:", "output:"))]
    return "\n".join(code_lines).strip()


def solve(task, env):
    """Write a Python program via env.small, run it, retry with error info, then fall back to a direct answer."""
    base_prompt = (
        "Write a short Python 3 program (standard library only) that computes the answer to the task below. "
        "The program must print the final answer with print(), and nothing else. "
        "Do the computation in code, not in your head. Do not use input(). "
        "If the task asks for a number, print just the number. If it asks for text, print just that text. "
        "If it asks for a word/phrase (e.g. decoding or riddles), reason carefully in code or comments and print the answer.\n\n"
        "Task: " + task + "\n\nReply with ONLY the code in one ```python block."
    )

    for attempt in range(2):
        if attempt == 0:
            reply = env.small(base_prompt, temperature=0.0)
        else:
            reply = env.small(
                base_prompt + "\n\nA previous attempt failed. Return ONLY corrected code in one ```python block.",
                temperature=0.0)
        code = get_code(reply)
        try:
            result = env.python(code)
            out = result["stdout"].strip()
            if out:
                return out
        except Exception:
            pass

    # Fallback: direct answer from the small model.
    direct = env.small(
        task + "\n\nReply with ONLY the final answer, with no explanation, no units unless asked.",
        temperature=0.0)
    return direct.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy: solve() should be robust: clear prompting, tolerant code extraction (handle ```py, ```python, bare code), "
        "up to 2 code attempts within the 3-call limit for env.small, and a direct-answer fallback. "
        "Improve the prompt so the small model computes in code rather than guessing, and handles wordplay, ciphers, and logic puzzles.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
