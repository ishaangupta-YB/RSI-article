
"""Version 1, written by the agent. Strategy: have the small model write a Python
program that computes the answer, run it, retry once, then fall back to asking
the small model directly."""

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


CODE_PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to the task below and prints ONLY the final answer, formatted exactly as the task "
    "requests (same units, fraction form, hex form, decimal places, etc.).\n"
    "Guidelines:\n"
    "- Compute with code, never guess. Use exact math where possible: fractions.Fraction "
    "for probabilities/ratios, itertools or brute force for dice/cards, int(s, 16) and "
    "hex() for hex arithmetic, string slicing/reversal for word puzzles.\n"
    "- If the task asks for a reduced fraction, print it as 'a/b'. If it asks for hex, "
    "print with 0x prefix. If it asks for a decimal, print the exact value.\n"
    "- The program must print exactly one line: the final answer.\n"
    "- Do not explain anything; reply with only the code, no markdown fences.\n\n"
    "TASK: "
)

DIRECT_PROMPT = (
    " Answer with only the final answer, formatted exactly as requested. "
    "Think carefully, compute step by step, then give the final value alone."
)


def run_code(env, code):
    try:
        out = env.python(code)
    except Exception:
        return None
    if not isinstance(out, dict):
        return str(out) if out is not None else None
    stdout = (out.get("stdout") or "").strip()
    if stdout:
        return stdout.splitlines()[-1].strip()
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    low = task.lower()
    wants_code = any(k in low for k in (
        "probability", "odds", "fraction", "hex", "0x", "dice", "coin",
        "how many", "calculate", "compute", "sum", "total", "percent",
        "solve", "bits", "binary", "average", "count", "flip", "roll"))
    if wants_code:
        code = env.small(CODE_PROMPT + task, temperature=0.0, max_tokens=400)
        if code:
            code = code.strip()
            if code.startswith(FENCE):
                lines = code.splitlines()
                code = "\n".join(l for l in lines if not l.strip().startswith(FENCE))
            ans = run_code(env, code)
            if ans is not None:
                return ans
            # one retry: ask for a fixed program
            code2 = env.small(
                CODE_PROMPT + task + "\n\nA previous attempt failed. Keep it very simple, "
                "wrap it in try/except, and always print an answer.",
                temperature=0.3, max_tokens=400)
            if code2:
                c = code2.strip()
                if c.startswith(FENCE):
                    c = "\n".join(l for l in c.splitlines() if not l.strip().startswith(FENCE))
                ans = run_code(env, c)
                if ans is not None:
                    return ans
    # fallback: answer directly
    return env.small(task + DIRECT_PROMPT, temperature=0.0, max_tokens=400)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method, not just the listed cases.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
