
"""Version 2. solve() now writes more careful programs: exact enumeration, fractions module for probabilities, strict output-format matching, and a retry that feeds back the error."""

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


def grab_code(reply):
    """Pull Python code out of a small-model reply."""
    if FENCE + "python" in reply:
        chunks = reply.split(FENCE + "python")[1:]
        for c in chunks:
            code = c.split(FENCE, 1)[0].strip()
            try:
                compile(code, "<s>", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
        code = chunks[0].split(FENCE, 1)[0].strip()
    else:
        code = reply.strip()
        # strip stray fences
        if code.startswith(FENCE):
            code = code.split("\n", 1)[1] if "\n" in code else code
        if code.endswith(FENCE):
            code = code.rsplit(FENCE, 1)[0]
    return code.strip()


SCRIPT_PROMPT = (
    "Write a complete Python 3 program (standard library only) that computes the answer to this task:\n\n"
    "{task}\n\n"
    "Strict rules for the program:\n"
    "- Compute the answer EXACTLY by reasoning in code. Never guess, never use random sampling; "
    "enumerate all possibilities exhaustively (e.g. itertools.product over every die face or coin flip) when counting outcomes.\n"
    "- For probabilities and odds, use the fractions module and print the reduced fraction as 'numerator/denominator' "
    "(e.g. print(f'{p.numerator}/{p.denominator}')) unless the task asks for a decimal.\n"
    "- If the task asks for a hexadecimal value, print it in the exact format shown in the task "
    "(include the '0x' prefix if the task's examples use it; use hex() or format as appropriate; negative values as -0x...).\n"
    "- If the task asks for a list of words, manipulate the list exactly as instructed and print it joined in the exact requested format.\n"
    "- Read the output-format instructions in the task very carefully and match them character for character.\n"
    "- Print exactly one line: the final answer, nothing else. No labels, no explanation.\n"
    "Reply with ONLY the code in one {f}python block."
)

RETRY_PROMPT = (
    "The following Python program failed:\n\n{code}\n\nError:\n{err}\n\n"
    "Task it was meant to solve:\n{task}\n\n"
    "Write a corrected, simpler Python 3 program that prints exactly one line: the final answer. "
    "Compute exactly (enumerate all cases, use fractions for probabilities). "
    "Reply with ONLY the code in one {f}python block."
)


def solve(task, env):
    code = grab_code(env.small(SCRIPT_PROMPT.format(task=task, f=FENCE), temperature=0.0))
    result = None
    try:
        result = env.python(code)
    except Exception:
        result = {"stdout": "", "stderr": "crashed"}
    if not result["stdout"].strip() or result["stderr"]:
        err = (result.get("stderr") or "empty output")[:400]
        code2 = grab_code(env.small(RETRY_PROMPT.format(code=code[:600], err=err, task=task, f=FENCE), temperature=0.0))
        try:
            result2 = env.python(code2)
            if result2["stdout"].strip() and not result2["stderr"]:
                return result2["stdout"].strip()
        except Exception:
            pass
        # last resort: ask the small model directly
        return env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0).strip()
    # keep only the last non-empty line in case of stray prints
    lines = [l for l in result["stdout"].strip().splitlines() if l.strip()]
    return (lines[-1] if lines else result["stdout"].strip()).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        + ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method, not just the listed cases.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nTASKS YOU GOT WRONG:\n" + cases
        + "\n\nGuidance: solve() should keep using env.small to write a program and env.python to run it. "
        "Make the program-writing prompt force exact computation (exhaustive enumeration, fractions.Fraction for probabilities, "
        "exact output formatting including prefixes like 0x), since the small model is bad at mental arithmetic. "
        "On failure, retry with the error message included, then fall back to asking the small model directly. "
        "Make code extraction from the reply robust.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
