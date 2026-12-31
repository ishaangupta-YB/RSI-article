
"""Version 3: solve() gets up to two independent programs from the small model
(a second, more careful prompt if the first fails), then falls back to a direct
answer. The code instructions stress: lookup tables for facts, reversing with
slicing, inclusive quantifiers like 'at least', and exact output formatting."""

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


def _blocks(reply):
    """Extract candidate code blocks from a small-model reply."""
    parts = reply.split(FENCE + "python")[1:]
    blocks = []
    for p in parts:
        b = p.split(FENCE, 1)[0]
        if b.strip():
            blocks.append(b)
    if not blocks and reply.strip():
        blocks = [reply]
    return blocks


def _is_number(s):
    try:
        float(s)
        return True
    except ValueError:
        return False


def _normalize(text):
    """Trim a raw answer to a short final-answer string."""
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1].strip()
    # Strip common labels / prefixes.
    for prefix in ("Answer:", "answer:", "ANSWER:", "Final answer:", "Answer is", "answer is"):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    t = ans.strip()
    # Integer printed as a float (2400.0 -> 2400).
    if t.endswith(".0") and _is_number(t):
        ans = t[:-2]
    return ans


def _run_program(code, env):
    """Run a candidate program; return cleaned stdout or None."""
    try:
        out = env.python(code)
    except Exception:
        return None
    stdout = (out.get("stdout") or "").strip()
    if stdout:
        return _normalize(stdout)
    return None


BASE_RULES = (
    "Rules:\n"
    "- No explanation, no labels, no units, no extra text: print only the answer.\n"
    "- Match the exact format the task asks for (capitalization, punctuation, "
    "comma spacing, integer vs decimal, word order).\n"
    "- Do the actual computation in code; do not hard-code a guessed answer.\n"
    "- Print integers as integers (no trailing .0).\n"
    "- If the task includes an example, use it only to understand the format; "
    "compute the answer for the actual question data.\n\n"
    "TASK:\n"
)

CODE_INSTRUCTIONS = (
    "Write a self-contained Python 3 program (standard library only) that computes "
    "the answer to the task below and prints ONLY the final answer with print().\n"
    + BASE_RULES
)

CODE_INSTRUCTIONS_CAREFUL = (
    "Write a self-contained Python 3 program (standard library only) that computes "
    "the answer to the task below and prints ONLY the final answer with print().\n"
    "Be very careful and literal. Helpful techniques:\n"
    "- Encode facts from the task in dictionaries/lists and compute from them "
    "(e.g. legs_per_animal = {'spider': 8, 'butterfly': 6, 'firefly': 6, 'sheep': 4, 'sea slug': 0}).\n"
    "- Read quantifiers precisely: 'at least 2' means 2 or more (inclusive).\n"
    "- For counting/probability, enumerate all outcomes explicitly (e.g. with itertools.product) "
    "instead of using a formula from memory.\n"
    "- To spell a word backward use word[::-1].\n"
    "- For family relationships, reason in comments step by step, then print the answer word.\n"
    "- For word/letter puzzles, manipulate the string in code.\n"
    "- If the task includes an example, use it only to understand the format; "
    "compute the answer for the actual question data.\n"
    "Rules:\n"
    "- No explanation, no labels, no units, no extra text: print only the answer.\n"
    "- Match the exact format the task asks for.\n"
    "- Print integers as integers (no trailing .0).\n\n"
    "TASK:\n"
)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: small model writes a program that computes the answer.
    reply = env.small(
        CODE_INSTRUCTIONS + task + "\n\nReply with the program in one " + FENCE + "python code block.",
        max_tokens=400,
    )
    for b in _blocks(reply):
        ans = _run_program(b, env)
        if ans is not None:
            return ans
    # Attempt 2: a second, more careful program-writing prompt.
    reply2 = env.small(
        CODE_INSTRUCTIONS_CAREFUL + task + "\n\nReply with the program in one " + FENCE + "python code block.",
        max_tokens=400,
    )
    for b in _blocks(reply2):
        ans = _run_program(b, env)
        if ans is not None:
            return ans
    # Fallback: ask the small model directly for the answer.
    direct = env.small(
        task + "\n\nReply with only the final answer itself (a single word, number, or short phrase). No explanation, no restating the question.",
        max_tokens=400,
    )
    return _normalize(direct)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The small model is weak at arithmetic and spelling but decent at writing short Python programs, so solve() should usually have it write a program that computes the answer, run that with env.python, and only fall back to answering directly.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
