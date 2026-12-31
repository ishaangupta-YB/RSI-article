
"""Version 2. More robust solve(): better prompting, error-repair loop, answer formatting."""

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
    """Extract Python code from a small-model reply."""
    if FENCE + "python" in reply:
        reply = reply.split(FENCE + "python", 1)[1]
        return reply.split(FENCE, 1)[0].strip()
    if FENCE in reply:
        return reply.split(FENCE, 1)[1].split(FENCE, 1)[0].strip()
    return reply.strip()


def _clean_answer(text):
    """Tidy a final answer string."""
    a = text.strip()
    # Remove surrounding quotes if the whole answer is quoted.
    if len(a) >= 2 and a[0] == a[-1] and a[0] in "\"'":
        a = a[1:-1]
    # Turn integral floats like "-250.0" into "-250".
    try:
        f = float(a)
        if f == int(f) and abs(f) < 1e15:
            return str(int(f))
    except ValueError:
        pass
    return a


SOLVE_PROMPT = """You are a careful programmer. Write a complete Python 3 program (standard library only) that solves the task below and prints the final answer.

Requirements:
- First, in comments, reason step by step about what the task is really asking (watch for trick wording, e.g. family-relationship puzzles, off-by-one errors).
- Then compute the answer with code. Never do arithmetic in your head; put every calculation in the code.
- If the task asks for hex/binary/octal, compute in Python ints and format with the requested prefix (e.g. hex() gives lowercase with 0x; handle negative values as -0x... not two's complement).
- If the task is a cipher, brute-force all shifts/keys and pick the output that is readable English.
- If the answer is a number, print it without units, without commas, and as an int when it is whole (print 250, not 250.0).
- End with exactly one print() of the final answer, and nothing else printed.

Task:
{task}
"""


def solve(task, env):
    prompt = SOLVE_PROMPT.format(task=task)
    last_stdout, last_err = "", ""

    # Up to two generation attempts plus one repair, within 3 small calls total.
    small_calls = 0
    code = None
    for attempt in range(2):
        if small_calls >= 3:
            break
        reply = env.small(prompt, temperature=0.0)
        small_calls += 1
        code = _code_from(reply)
        if not code:
            continue
        try:
            result = env.python(code)
        except Exception:
            result = {"stdout": "", "stderr": "execution failed"}
        last_stdout, last_err = result.get("stdout", ""), result.get("stderr", "")
        if last_stdout.strip() and not last_err.strip():
            return _clean_answer(last_stdout)
        if not last_err.strip():
            break  # ran fine but printed nothing; go to repair/fallback
        # Repair: show the error and ask for a fixed program.
        if small_calls < 3:
            prompt = (SOLVE_PROMPT.format(task=task)
                      + "\nYour previous program was:\n" + code
                      + "\nIt failed with this error:\n" + last_err[:500]
                      + "\nReturn a corrected complete program.")

    # Direct-answer fallback with the remaining small calls.
    if small_calls < 3:
        try:
            direct = env.small(
                "Answer this task. Think carefully about what is being asked, "
                "then reply with ONLY the final answer, nothing else.\n\n" + task,
                temperature=0.0)
            small_calls += 1
            d = _clean_answer(direct)
            if d:
                return d
        except Exception:
            pass

    if last_stdout.strip():
        return _clean_answer(last_stdout)
    return last_stdout.strip() or "I could not determine the answer."


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
                        for r in wrong)

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Guidelines:\n"
        "- Keep the strategy: solve() asks env.small to write a Python program, runs it with env.python, returns its stdout.\n"
        "- Respect limits: at most 3 env.small calls and 6 env.python calls per task.\n"
        "- Make code extraction and answer formatting robust (strip quotes, convert integral floats to ints, drop units).\n"
        "- On execution errors, retry once with the error message included in the prompt; then fall back to a direct answer.\n"
        "- Improve the program-writing prompt so the small model reasons about trick wording (family puzzles, ciphers, base conversion, sign formatting) inside the generated code.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
