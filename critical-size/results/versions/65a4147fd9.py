
"""Version 2, self-improved. solve() writes and runs a Python program per task,
with better prompts, robust code extraction, and a direct-answer fallback."""

FENCE = "`" * 3

CODE_PROMPT = (
    "You are a careful programmer. Write a short Python 3 program (standard library "
    "only) that computes the answer to the task below and prints exactly one line: "
    "the final answer, and nothing else.\n"
    "Guidelines:\n"
    "- First restate exactly what is being asked in a comment, then compute it. "
    "Reread the question to be sure the program computes the right thing.\n"
    "- Word problems: translate every detail carefully. Watch for trick phrasing "
    "(e.g. 'How many sisters does Linda's brother have?' counts Linda's sisters "
    "PLUS Linda herself).\n"
    "- Probabilities and ratios: use fractions.Fraction and print the reduced "
    "fraction, like Fraction(1, 60) printed as 1/60.\n"
    "- Counting 1 bits: use bin(n).count('1').\n"
    "- Use exact arithmetic (integers, fractions), never floating point for "
    "exact answers.\n"
    "- Print a plain number if the answer is numeric: no words, no units, no "
    "commas, even if the task says 'do not include units'.\n"
    "- If the answer is text, print it exactly as required.\n"
    "- If the task is a riddle or not computable, just print the answer as text.\n\n"
    "TASK: {task}\n\n"
    "Reply with only one ```python code block containing the program."
)

FIX_PROMPT = (
    "Your program for the task below ran but produced a wrong or empty result.\n"
    "TASK: {task}\n\nPROGRAM:\n{code}\n\nSTDOUT:\n{out}\nSTDERR:\n{err}\n\n"
    "Think about what the task is really asking, fix the program, and make it "
    "print only the final answer on one line (plain number, no units/words, "
    "fractions as reduced fractions). Reply with only one ```python code block."
)

DIRECT_PROMPT = (
    "Answer the task below. Think it through step by step, then reply with ONLY "
    "the final answer on the last line: a plain number (no units, no words) if "
    "numeric, a reduced fraction like 1/60 for probabilities, otherwise the exact "
    "text required.\n\nTASK: {task}"
)


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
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
    for marker in (FENCE + "python", FENCE):
        parts = reply.split(marker)[1:]
        if parts:
            first = parts[0]
            if FENCE in first:
                return first.split(FENCE, 1)[0]
            return first.strip()
    return reply.strip()


def clean_answer(text):
    """Trim program stdout down to a likely answer line."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else text.strip()


def _try_reverse(task):
    """Handle 'spell backward / reverse this word' style tasks locally."""
    low = task.lower()
    if "backward" in low or "reverse" in low:
        words = task.split()
        if words:
            target = words[-1].strip("?.!:;\"'(),")
            if target and target.lower() not in (
                "backward", "reverse", "word", "it", "this", "following:",
            ):
                return target[::-1]
        import re
        quoted = re.findall(r'"([^"]+)"|\'([^\']+)\'', task)
        if quoted:
            w = quoted[-1][0] or quoted[-1][1]
            return w[::-1]
    return None


def solve(task, env):
    """Answer one task: have the small model write a program, run it, read the answer."""
    rev = _try_reverse(task)
    if rev is not None:
        return rev

    # First attempt: generate and run a program.
    code = extract_code(env.small(CODE_PROMPT.format(task=task), max_tokens=400))
    run = env.python(code)
    out = run["stdout"].strip()
    if not run["stderr"].strip() and out:
        return clean_answer(out)

    # Up to two repair attempts.
    last_code = code
    for _ in range(2):
        fix = FIX_PROMPT.format(task=task, code=last_code, out=run["stdout"],
                                err=run["stderr"])
        code2 = extract_code(env.small(fix, max_tokens=400))
        run2 = env.python(code2)
        out2 = run2["stdout"].strip()
        if not run2["stderr"].strip() and out2:
            return clean_answer(out2)
        last_code, run = code2, run2

    # Last resort: ask the small model directly.
    direct = env.small(DIRECT_PROMPT.format(task=task), max_tokens=150)
    lines = [l.strip() for l in direct.strip().splitlines() if l.strip()]
    return lines[-1] if lines else direct.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) +
        "\nGOT: " + str(r["got"])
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
