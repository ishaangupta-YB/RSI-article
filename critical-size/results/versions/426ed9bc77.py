
"""Version 3: solve() writes and runs a Python program via the small model,
with retries and error feedback, then falls back to direct answering.
Emphasis on exact output formatting (prefixes, decimals, base conversion)
and on computing rather than guessing. improve() uses env.trial."""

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
- It must COMPUTE the answer in code (arithmetic, string/list operations), not print a hardcoded guess. Encoding needed factual data as literals is fine.
- Print exactly one line with print(): ONLY the final answer, in exactly the format the task requests. Copy the format from the task precisely:
  * If the task shows a prefix like "0x" or "Answer:" in its examples or its own wording, include that prefix exactly. If the task says "reply only with the final hexadecimal value" and elsewhere writes values like 0x3, print with the 0x prefix (e.g. print(hex(...)) gives lowercase 0x...).
  * If it asks for a probability or expected value, compute it exactly using the fractions module (e.g. from fractions import Fraction) and print it as a plain decimal like 0.375 (print(float(Fraction(...)))). Do NOT round to few digits.
  * If it asks for base conversion, compute it in code (repeated divmod), using lowercase letters for digits above 9.
  * If it asks for a count, number, or string result, print just that.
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

Write a corrected complete Python 3 program. Same strict requirements: no input/stdin/argv, compute the answer in code, print exactly one line containing only the final answer in the exact format the task requests (including any prefix like 0x if the task's examples show it). Reply with one ```python code block.
"""

CHECK_PROMPT = """The following Python program ran without errors on a task, but the answer may be wrong.

Task:
{task}

Program:
{code}

It printed: {out}

If the program is correct, reply with exactly the same program. If it is wrong (wrong formula, wrong output format, misread the task), reply with a corrected complete Python 3 program. Same strict requirements: no input, compute in code, print exactly one line with only the final answer in the exact requested format. Reply with one ```python code block.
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
    bad = ("usage:", "traceback", "i cannot", "as an ai", "sorry",
           "none", "nan", "error")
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
    # Attempt 3: ask the small model directly.
    try:
        ans = env.small(DIRECT_PROMPT + task, temperature=0.0, max_tokens=350)
        lines = [l.strip() for l in ans.strip().splitlines() if l.strip()]
        if lines:
            return lines[-1]
        return ans.strip()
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
        "so improve the general method, not just these cases. Pay special attention to "
        "output-format mismatches (e.g. missing 0x prefixes, wrong number of decimals) "
        "and to making the small model compute answers in Python rather than guess.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    best = source
    best_score = report["score"]
    try:
        new = extract(env.big(prompt))
        compile(new, "agent.py", "exec")
        if "def solve" in new and "def improve" in new:
            rep = env.trial(new)
            if rep["score"] > best_score:
                return new
            if rep["score"] >= best_score:
                best, best_score = new, rep["score"]
    except Exception:
        pass
    return best
