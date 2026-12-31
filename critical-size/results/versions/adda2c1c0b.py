
"""Version 2: solve() asks the small model to write a Python program, runs it, and falls back to direct answering."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a Python program out of a model reply, tolerating missing fences."""
    if not reply:
        return None
    if FENCE in reply:
        parts = reply.split(FENCE + "python")[1:]
        if not parts:
            parts = reply.split(FENCE)[1:]
        for p in parts:
            code = p.split(FENCE, 1)[0]
            try:
                compile(code, "prog.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    # Try to find the first "import" or "def " and take from there.
    for marker in ("import ", "from ", "def ", "s = ", "s=", "n = ", "n=", "text", "print("):
        idx = reply.find(marker)
        if idx > 0:
            code = reply[idx:]
            try:
                compile(code, "prog.py", "exec")
                return code
            except (SyntaxError, ValueError):
                pass
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


PROG_PROMPT = """Write a short Python 3 program that solves the task below. It must read the task from standard input and print ONLY the final answer to standard output (no extra words, no explanation, no markdown).

Rules:
- Use only the standard library.
- Do ALL arithmetic, base conversion, counting, bit counting, and cipher decoding in Python code, never in your head.
- Read the task text from sys.stdin.read() and parse the numbers/strings you need out of it with regex or split.
- Print exactly the answer the task asks for, nothing else.

Hints by task type:
- "Spell this word backward": find the word in the task text, print it reversed.
- "How many 1 bits in the binary representation of N": bin(N).count('1').
- "Decrypt this Caesar cipher text": try every shift 1-25, pick the one whose output has the most common English words (THE, AND, IS, OF, TO, IN, IT, FOR...). Print the decrypted text.
- "odds of rolling N or higher with dice like 1d20, 1d17": parse each NdM, compute the exact number of outcomes with sum >= N via dynamic programming or itertools.product, and print the reduced fraction count/total using fractions.Fraction.
- Base conversion: int(s, base) then format with lowercase digits.
- Hex/bit arithmetic: use Python ints and hex()/bin().

TASK:
{task}
"""


def run_program(code, task, env):
    """Execute candidate code with the task as stdin; return stripped stdout or None."""
    if not code:
        return None
    try:
        res = env.python(code, task)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    if not out:
        return None
    return out


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Call 1: have the small model write a program, run it, trust its stdout.
    try:
        reply = env.small(PROG_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        out = run_program(code, task, env)
        if out:
            return out
    except Exception:
        pass

    # Call 2: last-ditch program attempt with a shorter, more explicit instruction.
    try:
        reply = env.small(
            "Write a Python 3 program that reads the task from stdin (sys.stdin.read()) and prints only the final answer.\n"
            "Do all counting/arithmetic/cipher work in code. No markdown, just the code.\n\nTASK:\n"
            + task,
            temperature=0.0,
            max_tokens=400,
        )
        code = extract_code(reply)
        out = run_program(code, task, env)
        if out:
            return out
    except Exception:
        pass

    # Call 3: ask directly, with a nudge toward a terse answer.
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, no explanation.",
            temperature=0.0,
            max_tokens=200,
        )
        direct = (direct or "").strip()
        if direct:
            return direct
    except Exception:
        pass

    return ""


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
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey lessons: the small model is bad at arithmetic, spelling, counting, and ciphers, "
        "but good at writing short Python programs. Have solve() ask it to write a program, run it with env.python, "
        "and return stdout. Only fall back to direct answers if the program fails.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
