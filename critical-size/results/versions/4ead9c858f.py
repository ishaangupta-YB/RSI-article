
"""Version 1, written by a person. Strategy: have the small model write a Python
program that computes the answer, run it, retry once on failure, then fall back
to asking the small model directly."""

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
    """Pull Python code out of a reply: fenced blocks first, else the whole text."""
    parts = reply.split("```")
    candidates = []
    for i in range(1, len(parts), 2):
        block = parts[i]
        if block.startswith("python"): block = block[len("python"):]
        candidates.append(block.strip("\n"))
    candidates.append(reply.strip())
    for c in candidates:
        try:
            compile(c, "snippet.py", "exec")
            return c
        except (SyntaxError, ValueError):
            continue
    return candidates[0]


def run_program(task, env):
    """Ask the small model for a program that prints the answer; run it."""
    prompt = (
        "Write a short Python program that computes the answer to the task below "
        "and prints it with print(). The program must print ONLY the final answer "
        "(no explanation, no units, no extra text). Use the standard library only.\n\n"
        "TASK: " + task + "\n\n"
        "Reply with the program in one ```python code block."
    )
    code = extract_code(env.small(prompt))
    out = env.python(code)
    if out.get("stderr") or not (out.get("stdout") or "").strip():
        return None, code, (out.get("stderr") or "no output")
    return out["stdout"].strip(), code, None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    answer, code, err = run_program(task, env)
    if answer is None:
        # One retry, showing the error so the model can fix the program.
        prompt = (
            "The following Python program was meant to solve this task but failed.\n\n"
            "TASK: " + task + "\n\nPROGRAM:\n" + code + "\n\nERROR: " + (err or "empty output") + "\n\n"
            "Write a corrected short Python program that computes the answer and prints "
            "ONLY the final answer with print(). Standard library only.\n"
            "Reply with the program in one ```python code block."
        )
        code2 = extract_code(env.small(prompt))
        out = env.python(code2)
        if not out.get("stderr") and (out.get("stdout") or "").strip():
            answer = out["stdout"].strip()
    if answer:
        return answer
    # Fallback: ask the small model directly.
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
