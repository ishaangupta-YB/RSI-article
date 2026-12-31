
"""Version 1: solve() asks the small model to write a Python program, runs it, retries on failure."""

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


def extract_code(reply):
    """Pull a runnable Python program out of a model reply."""
    # Prefer fenced blocks.
    blocks = []
    parts = reply.split("```")
    for i in range(1, len(parts) - 1, 2):
        b = parts[i]
        if b.startswith("python"): b = b[6:]
        elif b.startswith("py"): b = b[2:]
        blocks.append(b.strip("\n"))
    if not blocks:
        # Maybe the model wrote bare code with no fences.
        b = reply.strip()
        if b.startswith(("import", "def ", "print", "from", "#")):
            blocks.append(b)
    # Pick the last block that compiles and prints something.
    best = None
    for b in blocks:
        try: compile(b, "prog.py", "exec")
        except (SyntaxError, ValueError): continue
        if "print" in b: return b
        best = best or b
    return best if best is not None else (blocks[-1] if blocks else reply.strip())


def clean_answer(s):
    """Trim a raw answer to just the final value."""
    s = s.strip()
    # Drop common filler lines; keep the last non-empty line.
    lines = [l.strip() for l in s.strip().splitlines() if l.strip()]
    if lines:
        s = lines[-1]
    s = s.strip().strip("`").strip()
    if s.startswith(("The answer is", "Answer:", "answer is", "Final answer:", "FINAL ANSWER:")):
        s = s.split(":", 1)[-1] if ":" in s else s[len("The answer is"):]
        s = s.strip()
    return s.strip()


PROGRAM_PROMPT = (
    "Write a short Python 3 program that computes the answer to the task below.\n"
    "Rules:\n"
    "- Read the task carefully; do exactly what it asks (exact numeric format matters).\n"
    "- Compute the answer with real computation, not by guessing.\n"
    "- End with a single line: print(answer) where answer is just the final value, no units, no words.\n"
    "- Use only the standard library.\n"
    "Reply with ONLY the code in one ```python block.\n\nTASK:\n"
)


def solve(task, env):
    """Answer one task: have the small model write a program, run it, return stdout."""
    last_reply = None
    for attempt in range(2):
        prompt = PROGRAM_PROMPT + task
        if attempt == 1 and last_reply is not None:
            prompt = PROGRAM_PROMPT + task + "\n\nYour previous attempt was wrong or failed. Write a simpler, more careful program."
        reply = env.small(prompt)
        last_reply = reply
        code = extract_code(reply)
        run = env.python(code)
        out = (run.get("stdout") or "").strip()
        err = (run.get("stderr") or "").strip()
        if out and not err:
            return clean_answer(out)
        if out:
            return clean_answer(out)
    # Fallback: ask the model directly for the final answer.
    return clean_answer(env.small(task + "\n\nReply with only the final answer, nothing else."))


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Keep the general strategy: solve() asks the small model to write a Python program, runs it with env.python, and returns its stdout.\n"
        "Fix any bugs you see and improve robustness (prompting, code extraction, retries, answer formatting, fallbacks).\n"
        "Do not exceed 3 env.small calls or 6 env.python calls per task.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
