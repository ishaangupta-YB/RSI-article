
"""Version 2: solve() has the small model write a Python program with a much more
explicit prompt (output format, careful reading, edge cases), runs it, and falls
back to direct answering. Tries up to 3 program attempts with varied prompts."""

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


PROGRAM_PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to the task below and prints exactly the final answer (and nothing else) using print().\n\n"
    "STRICT RULES:\n"
    "1. Read the task very carefully. Note every number, every instruction, and every "
    "formatting requirement. Follow each one exactly.\n"
    "2. If the task says to reply in a specific format (hexadecimal with 0x prefix, "
    "binary, decimal, negative sign, uppercase/lowercase, include units or not, etc.), "
    "format the printed output to match EXACTLY. For example: if it asks for a "
    "hexadecimal value, print hex(n) or format with 0x; if it says negative values "
    "should be shown as -0x3, handle signs correctly.\n"
    "3. Do all computation in code. Never hardcode an answer; compute it.\n"
    "4. If the task asks to count letters/characters in a text, copy the exact text "
    "from the task into the code as a string literal and count precisely (mind case "
    "and every occurrence).\n"
    "5. If the task is a cipher (Caesar, etc.), decrypt/encrypt it in code by trying "
    "shifts if needed and printing the plaintext exactly as required.\n"
    "6. If the task is a word problem, read carefully what period/quantity is asked "
    "(per day vs per week, etc.).\n"
    "7. Print ONLY the final answer string: no labels, no quotes, no explanation.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one {fence}python code block containing the program."
)

RETRY_PROMPT = (
    "A previous attempt at this task gave a wrong answer. Write a Python 3 program "
    "(standard library only) that computes the correct answer and prints exactly the "
    "final answer with print(), matching any format the task requests (hex/decimal/"
    "binary, case, units, sign). Be extremely careful: re-read the task, check every "
    "number and every requirement, and double-check the logic before finalizing.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one {fence}python code block containing the program."
)


def _code_from(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = None
        # try bare fence
        if FENCE in reply:
            seg = reply.split(FENCE, 1)[1]
            return seg.split(FENCE, 1)[0]
        return None
    return parts[0].split(FENCE, 1)[0]


def _run_program(task, env, prompt):
    """Have the small model write a program, run it, return cleaned stdout or None."""
    reply = env.small(prompt.format(task=task, fence=FENCE))
    code = _code_from(reply)
    if not code:
        return None
    try:
        compile(code, "task.py", "exec")
    except (SyntaxError, ValueError):
        return None
    out = env.python(code)
    text = (out.get("stdout") or "").strip()
    if not text and out.get("stderr"):
        return None
    return text or None


def _direct(task, env):
    """Ask the small model directly; return last non-empty line or None."""
    try:
        reply = env.small(
            task + "\n\nReply with only the final answer, nothing else."
        ).strip()
    except Exception:
        return None
    if not reply:
        return None
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    return lines[-1] if lines else reply


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompts = [PROGRAM_PROMPT, RETRY_PROMPT, PROGRAM_PROMPT]
    for prompt in prompts:
        try:
            text = _run_program(task, env, prompt)
        except Exception:
            text = None
        if text:
            return text
    # Fallback: direct answers from the small model, twice.
    for _ in range(2):
        text = _direct(task, env)
        if text:
            return text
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
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        "Hints: the small model is weak at arithmetic/spelling but decent at writing "
        "short Python programs, so solve() should make it write a program and run it "
        "with env.python, returning the program's stdout. The program prompt should "
        "stress: exact output formatting (hex with 0x, sign, case, units), careful "
        "reading of word problems (per day vs per week), exact string handling for "
        "letter counting, and solving ciphers in code. Keep a direct-answer fallback. "
        "Respect the limits: at most 3 small calls and 6 python runs per task.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
