
"""Version 3: solve() writes and runs a Python program via the small model
(with retries on errors AND on insane output, format-aware prompting), then
falls back to direct answering with careful answer extraction.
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
- It must compute the answer in code (do arithmetic, string/list operations in Python), not just print a hardcoded guess — except that encoding factual data (like number of legs per animal, or a cipher alphabet) as literals in the code is good.
- Print exactly one line with print(): ONLY the final answer, in exactly the format the task requests. No label, no explanation, no 'Answer:', no surrounding sentence.
- Match the requested format precisely:
  * If the task shows an example of the answer format (like 0x3bc140fbc618d350), match it exactly, including prefixes like 0x and leading zeros.
  * If it asks for hexadecimal, use hex() or format(x, 'x') as appropriate; include the 0x prefix if the task's examples or wording imply it.
  * If it asks for base conversion with base > 10, use lowercase letters for digits above 9.
  * If it asks for a count, print an integer (never a float or decimal).
  * If it asks for a probability or fraction, compute it exactly with the fractions module and print it in the requested form.
  * If it asks for text (e.g. decrypted/transformed), print only that text, preserving the original case pattern where the task implies it.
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

Write a corrected complete Python 3 program. Same strict requirements: no input/stdin/argv, compute the answer in code, print exactly one line containing ONLY the final answer in exactly the format the task requests (match any example format shown, e.g. a 0x prefix for hex). Reply with one ```python code block.
"""

DIRECT_PROMPT = """Answer this task. Think step by step briefly, then give ONLY the final answer on the last line, in exactly the format requested (no explanation on that line, no restating the question, no 'Answer:' prefix).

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
           "the answer is", "in base", "is the answer")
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
        return ("ERR", "output did not look like a bare final answer: "
                + ans[:150], body)
    except Exception:
        return None


def _direct(task, env, prompt):
    try:
        ans = env.small(prompt, temperature=0.0, max_tokens=350)
        lines = [l.strip() for l in ans.strip().splitlines() if l.strip()]
        if lines:
            return lines[-1].strip().strip('.').strip()
        return ans.strip()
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
    # Attempt 2: corrected program using the error (or the insane output).
    if r and r[0] == "ERR":
        r2 = _try_program(task, env, RETRY_PROMPT.format(
            task=task, code=r[2], err=r[1]))
        if r2:
            results.append(r2)
            if r2[0] == "OK":
                return r2[1]
    # Attempt 3: ask the small model directly.
    ans = _direct(task, env, DIRECT_PROMPT + task)
    if ans:
        return ans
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
