
"""Version 2. solve() now: asks the small model for a Python script, runs it,
retries with the error message, and falls back to a direct answer. Prompts
stress exact output formatting (prefixes like 0x, wording, etc.)."""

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


def _code_from(reply):
    """Pull Python code out of a model reply."""
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python")[1]
        return code.split(FENCE)[0].strip()
    if FENCE in reply:
        return reply.split(FENCE)[1].split(FENCE)[0].strip()
    return reply.strip()


def solve(task, env):
    """
    Strategy: most of these tasks are small computations or transformations.
    Ask the small model to write a program that computes the answer and prints
    it, run the program, and retry with the error message if it crashes.
    If that fails, ask the small model for the answer directly.
    """
    calls = 0

    script_prompt = (
        "Task: " + task + "\n\n"
        "Write a short Python program (standard library only) that computes the answer to this task.\n"
        "Hard-code the specific data from the task (numbers, strings, lists) into the program.\n"
        "The program must end with a single print() of the final answer.\n"
        "Print the answer in EXACTLY the format the task asks for: if the task asks for a "
        "hexadecimal value, print it with the 0x prefix (like 0x1a2b); if it asks for a word, "
        "sentence or phrase, print it in the requested capitalization and punctuation; if it "
        "asks for a number, print just the number. Print nothing else.\n"
        "Reply with the code inside a " + FENCE + "python block and nothing else."
    )
    reply = env.small(script_prompt, temperature=0.0)
    calls += 1
    code = _code_from(reply)

    result = None
    try:
        result = env.python(code)
        if not result["stderr"] and result["stdout"].strip():
            return result["stdout"].strip()
    except Exception:
        result = None

    # Retry: show the error / bad output so the model can fix the program.
    if calls < 3:
        err = (result or {}).get("stderr", "no output produced")
        out = (result or {}).get("stdout", "")
        retry = (
            "Task: " + task + "\n\n"
            "Your previous program was:\n" + code + "\n\n"
            "It produced this error:\n" + (err or "(none)") + "\n"
            "and this output:\n" + (out or "(empty)") + "\n\n"
            "Fix the program so it prints only the final answer in the exact format the task "
            "requires (include prefixes like 0x for hexadecimal if asked). "
            "Reply with the corrected code in a " + FENCE + "python block only."
        )
        reply = env.small(retry, temperature=0.0)
        calls += 1
        code2 = _code_from(reply)
        try:
            result = env.python(code2)
            if not result["stderr"] and result["stdout"].strip():
                return result["stdout"].strip()
        except Exception:
            pass

    # Final fallback: answer directly, restating the formatting requirement.
    if calls < 3:
        direct = (
            task + "\n\nReply with only the final answer, exactly in the format the task "
            "requests (e.g. for hexadecimal include the 0x prefix). No explanation."
        )
        return env.small(direct, temperature=0.0).strip()

    # Last resort: whatever the last run printed.
    if result and result["stdout"].strip():
        return result["stdout"].strip()
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy notes: the script-running approach works but formatting must be exact "
        "(e.g. hex answers need the 0x prefix; cipher answers must be the decrypted text, not "
        "the input). Make sure solve() enforces the exact output format the task asks for, "
        "retries with the error message when the generated program crashes, and only falls "
        "back to a direct answer as a last resort. Consider handling common task families "
        "(arithmetic/hex expressions, Caesar ciphers, counting problems, string transformations) "
        "robustly, but keep the method general for unseen tasks. You may use env.trial(source) "
        "to check a candidate before committing.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
