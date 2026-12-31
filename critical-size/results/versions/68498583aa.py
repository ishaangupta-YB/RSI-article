
"""Version 1, self-improved. solve() writes and runs a Python program per task."""

FENCE = "`" * 3

CODE_PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to the task below and prints exactly the final answer (and nothing else) on the "
    "last line of stdout.\n"
    "Rules:\n"
    "- The program must print the answer; do not explain.\n"
    "- Compute carefully; do not guess. Use exact arithmetic where possible.\n"
    "- If the answer is a number, print it plainly (no words, no commas).\n"
    "- If the answer is text, print it exactly as required.\n"
    "- If the task is impossible / no valid answer, print -1 or the word the task asks for.\n\n"
    "TASK: {task}\n\n"
    "Reply with only one ```python code block containing the program."
)

FIX_PROMPT = (
    "Your program for the task below failed or gave a wrong-looking result.\n"
    "TASK: {task}\n\nPROGRAM:\n{code}\n\nSTDOUT:\n{out}\nSTDERR:\n{err}\n\n"
    "Write a corrected short Python 3 program that prints only the final answer. "
    "Reply with only one ```python code block."
)

DIRECT_PROMPT = (
    "Answer the task below. Reply with only the final answer, nothing else.\n\nTASK: {task}"
)


def extract(reply):
    """Find the file in a reply."""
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


def extract_code(reply):
    """Extract a python code block from a reply (whole block if unterminated)."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        return reply.strip()
    first = parts[0]
    if FENCE in first:
        return first.split(FENCE, 1)[0]
    return first.strip()


def clean_answer(text):
    """Trim program stdout down to a likely answer line."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else text.strip()


def solve(task, env):
    """Answer one task: have the small model write a program, run it, read the answer."""
    # Quick special case: spell a word backward.
    words = task.split()
    if words and words[0] == "Spell" and "backward" in task and "->" in task:
        # e.g. 'Spell this word backward (example: sun -> nus): Marsi'
        target = words[-1].strip("?.!:\"'")
        if target and target.lower() not in ("this", "word", "backward"):
            return target[::-1]

    prompt = CODE_PROMPT.format(task=task)
    code = extract_code(env.small(prompt, max_tokens=400))
    run = env.python(code)
    if not run["stderr"].strip() and run["stdout"].strip():
        return clean_answer(run["stdout"])

    # One repair attempt.
    fix = FIX_PROMPT.format(task=task, code=code, out=run["stdout"], err=run["stderr"])
    code2 = extract_code(env.small(fix, max_tokens=400))
    run2 = env.python(code2)
    if not run2["stderr"].strip() and run2["stdout"].strip():
        return clean_answer(run2["stdout"])

    # Last resort: ask the small model directly.
    direct = env.small(DIRECT_PROMPT.format(task=task), max_tokens=100)
    return direct.strip()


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
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
