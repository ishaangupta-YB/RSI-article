
"""Version 3: solve() gets the small model to write a computing program,
with stronger prompting (exact arithmetic, format matching), a repair loop,
and a step-by-step direct fallback. Output is normalized (ints like 2400.0
-> 2400, quotes/labels stripped, last line wins)."""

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
    # Strip common label prefixes on the final line.
    low = ans.lower()
    for pref in ("answer:", "final answer:", "the answer is", "result:"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            low = ans.lower()
    ans = ans.strip().strip(".").strip() if ans.endswith(".") and not _is_number(ans[:-1]) else ans
    t = ans.strip()
    # Integer printed as a float (2400.0 -> 2400).
    if t.endswith(".0") and _is_number(t):
        ans = t[:-2]
    # Strip wrapping quotes.
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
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
    "the answer to the task below and prints ONLY the final answer with print().\n"
    "Rules:\n"
    "- No explanation, no labels, no units, no extra text: print only the answer.\n"
    "- Match the exact format the task asks for (capitalization, punctuation, "
    "comma spacing, integer vs decimal, fraction vs decimal, word order, units).\n"
    "- Do the actual computation in code; never hard-code a guessed answer.\n"
    "- Compute EXACTLY, never with floating point when exactness matters: use "
    "math.comb, integer arithmetic, or fractions.Fraction for probabilities, "
    "counts, ratios and sums. Convert to the requested format only at the end "
    "(e.g. print the Fraction as 'num/den' reduced if a fraction is asked for, "
    "or as an exact decimal via Fraction if a decimal is asked for).\n"
    "- Print integers as integers (no trailing .0).\n"
    "- Parse the specific numbers/strings in the task carefully; re-read the task "
    "before coding to make sure you answer exactly what is asked.\n\n"
    "TASK:\n"
)

DIRECT_INSTRUCTIONS = (
    "\n\nWork through it step by step briefly, then give the final answer on the "
    "last line by itself, with no labels or extra text."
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
    first_code = None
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
            first_code = b
            break
    # Attempt 2: one repair round for the failing program.
    if last_err and first_code is not None:
        fix_prompt = (
            "The following Python program failed:\n" + FENCE + "python\n" + first_code + "\n" + FENCE + "\n"
            "Error:\n" + last_err[:300] + "\n\n"
            "Rewrite it so it runs correctly and prints ONLY the final answer to this task:\n" + task +
            "\nUse exact arithmetic (fractions.Fraction / integers) and match the requested output format.\n"
            "Reply with the corrected program in one " + FENCE + "python code block."
        )
        fix = env.small(fix_prompt, max_tokens=400)
        for b in _blocks(fix):
            ans = _run_program(b, env)
            if ans is not None:
                return ans
    # Attempt 3: run any remaining blocks from the first reply.
    for b in blocks[1:]:
        ans = _run_program(b, env)
        if ans is not None:
            return ans
    # Fallback: ask the small model directly for the answer.
    direct = env.small(task + DIRECT_INSTRUCTIONS, max_tokens=400)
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
