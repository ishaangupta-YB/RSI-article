
"""Version 1: solve() has the small model write a Python program, runs it, and returns its stdout."""


def solve(task, env):
    """Answer one task by having the small model write a program that computes the answer."""
    sys = (
        "You write short Python programs that compute exact answers.\n"
        "Rules:\n"
        "- The program must PRINT the final answer and nothing else.\n"
        "- Print in the simplest natural form: integers without decimals; probabilities/decimals as plain numbers.\n"
        "- If the task gives data, embed it literally in the code.\n"
        "- Use only the Python standard library.\n"
        "- Reply with ONE ```python code block containing the program, nothing else."
    )

    def run_attempt(prompt):
        reply = env.small(prompt, system=sys)
        code = extract_code(reply)
        if not code:
            return None, "no code block in reply"
        try:
            r = env.python(code)
        except Exception as e:
            return None, "python error: " + str(e)
        if r.get("stderr"):
            return None, "runtime error: " + r["stderr"].strip().splitlines()[-1][:200]
        out = (r.get("stdout") or "").strip()
        if not out:
            return None, "empty stdout"
        return out, None

    # Attempt 1: standard program-writing prompt.
    out, err = run_attempt(
        "TASK: " + task + "\n\n"
        "Write a Python program that computes and prints the answer to this task."
    )
    if out is not None:
        return out

    # Attempt 2: retry with the error message, asking for a fix.
    out, err2 = run_attempt(
        "TASK: " + task + "\n\n"
        "A previous attempt failed with: " + str(err) + "\n"
        "Write a correct Python program that computes and prints the answer.\n"
        "Double-check the logic before writing it."
    )
    if out is not None:
        return out

    # Attempt 3: last resort - ask the small model to answer directly.
    try:
        direct = env.small(
            "TASK: " + task + "\n\nReply with only the final answer, nothing else.",
            max_tokens=200,
        ).strip()
    except Exception:
        direct = ""
    return direct if direct else (err2 or "no answer")


def extract_code(reply):
    """Extract a Python code block from a reply."""
    fence = "`" * 3
    blocks = []
    if fence + "python" in reply:
        for part in reply.split(fence + "python")[1:]:
            blocks.append(part.split(fence)[0])
    else:
        for part in reply.split(fence)[1::2]:
            blocks.append(part)
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "prog.py", "exec")
        except SyntaxError:
            continue
        if b and ("print" in b or "sys.stdout" in b):
            return b
    return blocks[0].strip() if blocks else ""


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
        "Keep the general strategy: solve() asks the small model to write a Python program "
        "that computes the answer, runs it with env.python, and returns its stdout. "
        "Fix any bugs you see and improve robustness (prompting, code extraction, retries, "
        "answer formatting, fallbacks). Do not exceed 3 env.small calls or 6 env.python calls per task.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
