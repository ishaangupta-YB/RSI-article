
"""Version 2. solve() generates and executes a Python script with strong
format instructions, with retries and a direct-answer fallback. improve()
uses env.big plus env.trial to validate the rewrite."""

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


SCRIPT_PROMPT = (
    "You are a careful programmer. Write a complete Python 3 program (standard library only) "
    "that solves the task below and prints the final answer.\n\n"
    "REQUIREMENTS:\n"
    "1. Parse the task carefully and compute the answer exactly (no floating point unless the "
    "task demands it; use fractions.Fraction for probabilities and reduce them).\n"
    "2. print() the final answer and NOTHING else - no labels, no explanation, no quotes.\n"
    "3. Match the exact output format the task demands: if the task shows examples like '0x1a' "
    "or asks for a hexadecimal value, print with the 0x prefix and lowercase; if it asks for a "
    "reduced fraction, print 'num/den' reduced with math.gcd; if it says 'no units', print only "
    "the bare number; if it wants a decimal, print the exact decimal it asks for.\n"
    "4. If the task is a word problem, translate it into arithmetic exactly as stated "
    "(e.g. 'finished half of a 114 piece puzzle' means 114//2 = 57 pieces placed).\n"
    "5. Keep it simple and make sure it runs without errors.\n\n"
    "TASK: {task}\n\n"
    "Reply with ONLY the Python code in one ```python block."
)


def _code_block(reply):
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0].strip()
    if FENCE in reply:
        return reply.split(FENCE, 1)[1].split(FENCE, 1)[0].strip()
    return reply.strip()


def solve(task, env):
    # Attempt 1: small model writes a script; we run it.
    try:
        reply = env.small(SCRIPT_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = _code_block(reply)
        result = env.python(code)
        out = (result.get("stdout") or "").strip()
        if out and not result.get("stderr"):
            return out
        # Attempt 2: fix the script using the error message.
        fix = (
            "This Python program failed:\n\n" + code +
            "\n\nError:\n" + (result.get("stderr") or "no output was printed") +
            "\n\nIt must solve this task and print ONLY the final answer:\n" + task +
            "\n\nReply with only the corrected Python code in one ```python block."
        )
        reply2 = env.small(fix, temperature=0.0, max_tokens=400)
        code2 = _code_block(reply2)
        result2 = env.python(code2)
        out2 = (result2.get("stdout") or "").strip()
        if out2:
            return out2
    except Exception:
        pass

    # Fallback: answer directly with careful format instructions.
    direct = (
        "Task: " + task + "\n\n"
        "Solve it step by step silently, then reply with ONLY the final answer, "
        "in exactly the format the task requests (include prefixes like 0x if asked, "
        "reduce fractions, no units if the task says so). No explanation."
    )
    try:
        ans = env.small(direct, temperature=0.0, max_tokens=400).strip()
        if ans:
            return ans
    except Exception:
        pass
    return ""


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method, not just the listed cases.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\n"
        + "SOME TASKS YOU GOT WRONG (study the expected vs got formats - format mismatches "
        "are as costly as wrong answers):\n" + cases
        + "\n\nIdeas: make solve() robust at extracting and running generated code; add "
        "retries using stderr; enforce exact answer formatting (0x prefixes, reduced "
        "fractions, bare numbers); consider computing candidate answers two independent "
        "ways and preferring the script's output; keep within the tool limits (3 small "
        "calls, 6 python runs per task).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    candidate = extract(env.big(prompt))

    # Validate the candidate; keep the better of it and the current file.
    try:
        rep_new = env.trial(candidate)
        rep_old = env.trial(source)
        if rep_new["score"] >= rep_old["score"]:
            return candidate
        return source
    except Exception:
        return candidate
