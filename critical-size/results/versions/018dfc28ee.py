
"""Version 3: solve() has the small model write a Python program that computes
the answer, runs it, repairs it if needed, then falls back to a direct answer.
Code instructions now include concrete strategies (brute-force ciphers, enumerate
outcomes for probabilities, exact list manipulation, relation reasoning) and a
few-shot example, since the small model is decent at code but weak at arithmetic."""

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
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    # Common artifact: an integer printed as a float (2400.0 -> 2400).
    t = ans.strip()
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


CODE_INSTRUCTIONS = (
    "Write a self-contained Python 3 program (standard library only) that computes "
    "the answer to the task below and prints ONLY the final answer with print().\n\n"
    "STRATEGIES (do the real computation in code; NEVER hard-code a guessed answer):\n"
    "- Word/number lists: build the exact list from the task, apply the operation "
    "(reverse, sort, filter...), join exactly as the requested format says. Use every item.\n"
    "- Probability/counting: enumerate ALL outcomes with itertools and count. For dice "
    "sums use itertools.product over the full ranges. Reduce fractions with "
    "math.gcd and print 'num/den'.\n"
    "- Ciphers (Caesar, etc.): brute-force ALL keys and score each decoding by English "
    "letter/word frequency; print the best decoding in the case the task uses.\n"
    "- Arithmetic/word problems: translate the numbers and relations into variables and "
    "compute step by step.\n"
    "- Logic/relation puzzles: encode the facts and derive the answer.\n"
    "- Match the exact requested format (capitalization, punctuation, spacing, units, "
    "'Answer with a single word' means print one lowercase word, etc.).\n"
    "- Print integers without a trailing .0.\n\n"
    "EXAMPLE TASK: Reverse this list of words: alpha, beta, gamma\n"
    "EXAMPLE PROGRAM:\n"
    "words = ['alpha', 'beta', 'gamma']\n"
    "print(', '.join(reversed(words)))\n\n"
    "TASK:\n"
)

DIRECT_SUFFIX = (
    "\n\nReply with only the final answer, nothing else. "
    "If it is a number, compute it carefully step by step, then give just the answer."
)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: small model writes a program that computes the answer.
    reply = env.small(
        CODE_INSTRUCTIONS + task + "\n\nReply with the program in one " + FENCE + "python code block.",
        max_tokens=400,
    )
    blocks = _blocks(reply)
    last_err = ""
    first = None
    for b in blocks:
        try:
            out = env.python(b)
        except Exception:
            continue
        stdout = (out.get("stdout") or "").strip()
        err = (out.get("stderr") or "").strip()
        if stdout:
            return _normalize(stdout)
        if err:
            last_err = err
            first = b
            break  # try to fix this program below
    # Attempt 2: one repair round for the failing program.
    if last_err and first is not None:
        fix_prompt = (
            "The following Python program failed:\n" + FENCE + "python\n" + first + "\n" + FENCE + "\n"
            "Error:\n" + last_err[:300] + "\n\n"
            "Rewrite it so it runs correctly and prints ONLY the final answer to this task:\n" + task +
            "\n\nReply with the corrected program in one " + FENCE + "python code block."
        )
        fix = env.small(fix_prompt, max_tokens=400)
        for b in _blocks(fix):
            ans = _run_program(b, env)
            if ans is not None:
                return ans
    # Attempt 3: run any remaining blocks from the first reply.
    for b in blocks:
        if b is first:
            continue
        ans = _run_program(b, env)
        if ans is not None:
            return ans
    # Fallback: ask the small model directly for the answer.
    direct = env.small(task + DIRECT_SUFFIX, max_tokens=400)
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
