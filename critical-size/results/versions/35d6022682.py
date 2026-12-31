
"""Version 2: solve() delegates computation to small-model-written Python run in env.python.
More robust prompting (brute force, ciphers, trick questions), better code extraction,
tolerant stdout handling, and a direct-answer fallback."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the agent file in a big-model reply."""
    for b in _code_candidates(reply):
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    # last resort: widest block
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        return (FENCE + "python").join(parts).rsplit(FENCE, 1)[0]
    return reply


def _code_candidates(reply):
    """Yield plausible Python code chunks from a reply, best first."""
    cands = []
    for m in re.finditer(r"```[a-zA-Z0-9_]*\r?\n(.*?)```", reply, re.S):
        cands.append(m.group(1))
    # unfenced triple-quote blocks
    if not cands:
        parts = reply.split(FENCE)[1::2]
        cands.extend(parts)
    cands.append(reply)  # whole reply, in case there were no fences
    return cands


def _extract_code(reply):
    """Pull runnable Python code out of a small-model reply."""
    best = None
    for c in _code_candidates(reply):
        b = c.strip()
        # strip a stray leading line like 'python' after a fence
        lines = b.split("\n")
        if lines and lines[0].strip().lower() in ("python", "py"):
            b = "\n".join(lines[1:]).strip()
        try:
            compile(b, "task.py", "exec")
        except (SyntaxError, ValueError):
            if best is None or len(b) > len(best):
                best = b
            continue
        return b
    return best if best else reply.strip()


def _clean(out):
    """Normalize program stdout into a single answer line."""
    if out is None:
        return ""
    txt = (out or "").strip()
    if not txt or txt == "None":
        return ""
    lines = [l.strip() for l in txt.split("\n") if l.strip()]
    if not lines:
        return ""
    # If the program printed several lines, the answer is usually the last.
    return lines[-1] if len(lines) > 1 else lines[0]


_PROGRAM_PROMPT = (
    "Write a short, self-contained Python 3 program (standard library only) that "
    "computes the answer to the task below and prints EXACTLY the final answer to "
    "stdout, with no other text, labels, or explanations.\n"
    "Guidelines:\n"
    "- Print the answer in the exact format the task asks for (e.g. a reduced "
    "fraction as 'a/b' using fractions.Fraction, a plain integer, a full decrypted "
    "sentence, etc.). Print the WHOLE answer, never a partial one.\n"
    "- Prefer direct computation or brute force over clever formulas. If you would "
    "enumerate cases, first estimate how many there are; if it is at most a few "
    "million, enumerate them with itertools.product; otherwise count with dynamic "
    "programming or math.\n"
    "- For cipher puzzles, try every plausible key (e.g. all 26 Caesar shifts) and "
    "score each candidate by English letter/word frequency, then print the full "
    "decrypted text for the best key.\n"
    "- For trick word problems, reason carefully about what is actually being asked "
    "and encode that reasoning in the code.\n"
    "- Do not use input(). Do not read files. No randomness without a fixed seed.\n\n"
    "TASK:\n"
)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = _PROGRAM_PROMPT + task
    # Attempt 1: program.
    code = _extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    out = env.python(code)
    ans = _clean(out.get("stdout"))
    if ans:
        return ans
    err = (out.get("stderr") or "")[:400]
    # Attempt 2: corrected program.
    code2 = _extract_code(env.small(
        prompt + "\nYour previous program crashed or printed nothing useful.\n"
        + ("STDERR:\n" + err + "\n" if err else "")
        + "Write a corrected program. Remember: print ONLY the final answer.",
        temperature=0.0, max_tokens=400))
    out2 = env.python(code2)
    ans2 = _clean(out2.get("stdout"))
    if ans2:
        return ans2
    err2 = (out2.get("stderr") or "")[:400]
    # Attempt 3: corrected program once more, then direct answer as last resort.
    code3 = _extract_code(env.small(
        prompt + "\nTwo previous attempts failed.\n"
        + ("STDERR:\n" + err2 + "\n" if err2 else "")
        + "Write a corrected program. Keep it simple and make sure it prints the "
        "final answer.",
        temperature=0.0, max_tokens=400))
    out3 = env.python(code3)
    ans3 = _clean(out3.get("stdout"))
    if ans3:
        return ans3
    # Last resort: ask the small model directly for the answer.
    direct = env.small(
        task + "\n\nReply with ONLY the final answer, in the exact format the task "
        "requests. No explanation, no code.",
        temperature=0.0, max_tokens=400).strip()
    return direct if direct else (ans or ans2 or ans3 or "")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "Keep the general strategy: solve() asks the small model to write a Python "
        "program that computes the answer, runs it with env.python, and returns its "
        "stdout. Fix any bugs you see and improve robustness (prompting, code "
        "extraction, retries, answer formatting, fallbacks). Do not exceed 3 env.small "
        "calls or 6 env.python calls per task.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
