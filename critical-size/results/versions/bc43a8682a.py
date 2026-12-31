
"""Version 3: solve() writes and runs a Python program via the small model
(with retries and error feedback), with stronger prompts that favor brute-force
computation, plus a cleaned-up direct-answer fallback.
improve() uses env.trial to validate candidate rewrites."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + \
             [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


CODE_PROMPT = """Write a complete Python 3 program that computes the answer to the task below.

Strict requirements:
- The program takes NO input: no stdin, no command-line arguments, no input() calls.
- Hardcode the task's specific data (numbers, strings, dice, etc.) as literals in the code, then COMPUTE the answer in code.
- Prefer brute force / exhaustive enumeration over clever math. Examples of the style expected:
  * Dice/probability: use itertools.product(range(1, sides+1), ...) over all dice, count outcomes, print as a reduced fraction with fractions.Fraction.
  * Base conversion: hardcode the number as a string, convert with int(s, from_base), then convert to the target base with a loop or divmod.
  * Caesar cipher: hardcode the ciphertext, loop over all 26 shifts, and pick the shift whose decryption has the most common English words (the, and, is, to, of, for, day, life, ...). Print the decryption.
  * String/list manipulation tasks (reverse, sort, swap count, alternating bits): just do the operation in code.
- Print exactly one line with print(): ONLY the final answer, in exactly the format the task requests (no label, no explanation, no 'Answer:'). If the task wants a reduced fraction like 331/816, print the Fraction (Fraction simplifies automatically).
- Standard library only.

Task:
"""

RETRY_PROMPT = """The following Python program was an attempt to solve a task, but it failed.

Task:
{task}

Program:
{code}

Error:
{err}

Write a corrected complete Python 3 program. Same strict requirements: no input/stdin/argv, hardcode the task data as literals and compute in code (brute force is fine), print exactly one line containing only the final answer in the requested format. Reply with one ```python code block.
"""

DIRECT_PROMPT = """Answer this task. Think step by step briefly, then give ONLY the final answer on the last line, in exactly the format requested (no explanation, no restating the question, no 'Answer:' prefix).

Task:
"""


def _extract_code(text):
    parts = text.split(FENCE + "python")
    if len(parts) > 1:
        return parts[1].split(FENCE, 1)[0]
    if FENCE in text:
        return text.split(FENCE, 1)[1].rsplit(FENCE, 1)[0]
    return text


def _looks_sane(ans):
    if not ans or len(ans) > 300:
        return False
    low = ans.lower()
    bad = ("usage:", "traceback", "i cannot", "as an ai", "sorry", "**")
    return not any(b in low for b in bad)


def _try_program(task, env, prompt):
    try:
        code = env.small(prompt, temperature=0.0, max_tokens=400)
        body = _extract_code(code)
        if not body.strip():
            return None
        out = env.python(body)
        ans = (out.get("stdout") or "").strip()
        if out.get("stderr"):
            return ("ERR", out.get("stderr")[:300], body)
        if _looks_sane(ans):
            return ("OK", ans, body)
        return ("ERR", "output did not look like a final answer: " + ans[:120], body)
    except Exception:
        return None


def _clean_direct(text):
    """Pull the most likely final answer out of a verbose small-model reply."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    # strip markdown bullets / numbering
    ans = ans.lstrip("-*• ").strip()
    for pref in ("answer:", "final answer:", "the answer is", "answer is",
                 "so the answer is", "result:", "output:"):
        low = ans.lower()
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            break
    # drop trailing markdown emphasis and trailing punctuation like '.'
    ans = ans.strip("*_`").strip()
    while ans.endswith(".") and not ans.replace(".", "").isdigit():
        ans = ans[:-1].strip()
    # if the line is long prose, keep only a short tail (likely the value)
    if len(ans) > 60:
        tail = ans.split()[-1].strip(".,;:")
        if tail:
            ans = tail
    return ans


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    results = []
    # Attempt 1: program.
    r = _try_program(task, env, CODE_PROMPT + task +
                     "\n\nReply with one ```python code block containing the program.")
    if r:
        results.append(r)
        if r[0] == "OK":
            return r[1]
    # Attempt 2: corrected program using the error.
    if r and r[0] == "ERR":
        r2 = _try_program(task, env, RETRY_PROMPT.format(task=task, code=r[2], err=r[1]))
        if r2:
            results.append(r2)
            if r2[0] == "OK":
                return r2[1]
    # Attempt 3: ask the small model directly, then clean its reply.
    try:
        ans = env.small(DIRECT_PROMPT + task, temperature=0.0, max_tokens=350)
        cleaned = _clean_direct(ans)
        if cleaned and _looks_sane(cleaned):
            return cleaned
    except Exception:
        pass
    # Last resort: any sane program output we saw.
    for r in results:
        if r[0] == "OK":
            return r[1]
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r.get("got"))
        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method, not just these cases.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    best = source
    try:
        new = extract(env.big(prompt))
        compile(new, "agent.py", "exec")
        if "def solve" in new and "def improve" in new:
            rep = env.trial(new)
            if rep["score"] > report["score"]:
                return new
            if rep["score"] >= report["score"]:
                best = new
    except Exception:
        pass
    return best
