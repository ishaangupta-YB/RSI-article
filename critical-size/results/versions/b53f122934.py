
"""Version 1: solve() writes and runs a Python program to compute the answer,
with retries and a direct-answer fallback. improve() keeps the same structure
and asks the big model to refine the general method."""

FENCE = "`" * 3


def _extract_block(reply, tag="python"):
    """Pull the first code block out of a reply (or the whole reply)."""
    if FENCE + tag in reply:
        reply = reply.split(FENCE + tag, 1)[1]
    if FENCE in reply:
        reply = reply.split(FENCE, 1)[0]
    return reply.strip()


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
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


def _clean(out):
    """Take the last non-empty line, drop common prefixes and a trailing period."""
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    low = ans.lower()
    for pref in ("answer:", "the answer is", "answer is", "result:"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            low = ans.lower()
    return ans.rstrip(".")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prog_prompt = (
        "Write a complete Python 3 program (standard library only) that computes the answer to the task below.\n"
        "Rules:\n"
        "- The program must not read input.\n"
        "- It must print exactly one line: the final answer, in the exact format the task asks for, and nothing else.\n"
        "- Use exact arithmetic where relevant: math.comb, math.factorial, fractions.Fraction, integer arithmetic.\n"
        "- For probabilities asked as reduced fractions, use fractions.Fraction. For probabilities asked as decimals, print the decimal.\n"
        "- If the task is not a calculation, the program can simply print the answer as a string literal.\n\n"
        "TASK: " + task + "\n\nReply with the program in one " + FENCE + "python code block."
    )
    code = _extract_block(env.small(prog_prompt))
    if code:
        r = env.python(code)
        out = (r.get("stdout") or "").strip()
        if out:
            return _clean(out)
        # One retry: show the error and ask for a fixed program.
        fix_prompt = (
            "This Python program was meant to answer a task but has a bug.\n\n"
            "TASK: " + task + "\n\nPROGRAM:\n" + FENCE + "python\n" + code + "\n" + FENCE +
            "\n\nERROR:\n" + ((r.get("stderr") or "the program printed nothing")[:400]) +
            "\n\nReply with the fixed program in one " + FENCE + "python code block."
        )
        code2 = _extract_block(env.small(fix_prompt))
        if code2:
            r2 = env.python(code2)
            out2 = (r2.get("stdout") or "").strip()
            if out2:
                return _clean(out2)
    # Fallback: answer directly with the small model.
    return env.small(task + "\n\nReply with only the final answer.").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The current solve() asks a small model to write a Python program, runs it with env.python, retries once on failure, and falls back to answering directly. Keep this general shape and make it more robust (better prompts, better answer cleaning, better fallbacks, smarter improve()).\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
