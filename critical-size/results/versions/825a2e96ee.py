
"""Version 2: stronger code-generation prompts, retry with a second code
attempt, and much more robust extraction/cleaning of answers."""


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


CODE_PROMPT = (
    "Write a short Python 3 program (standard library only) that COMPUTES the answer "
    "to this task and prints it. Never guess: do the arithmetic, enumeration, or string "
    "processing with real Python code (e.g. brute-force loops over possibilities, "
    "mathematical formulas, exact fractions with fractions.Fraction). Read any data "
    "embedded in the task text yourself as literals; do not use input(). "
    "The program's ONLY output must be the final answer, printed by a print() on the "
    "last line, with no labels, units, or explanation unless the task demands them.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only a ```python code block containing the program."
)

CODE_PROMPT2 = (
    "Task:\n{task}\n\n"
    "Solve it with a Python 3 script (standard library only). The script must compute "
    "the answer itself (loop/enumerate/calculate) and end with print(answer). No input(), "
    "no explanations. Output only one ```python block with the script."
)

ANSWER_PROMPT = (
    "{task}\n\n"
    "Solve this carefully. Do any needed arithmetic or reasoning step by step. "
    "Then, on the very last line, write exactly:\n"
    "ANSWER: <final answer>\n"
    "The final answer must be just the value (number, word, or phrase) in the exact "
    "format the task requests, with no units or extra words unless the task demands them."
)


def _code(reply):
    """Pull the first plausible code block out of a model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        return body.split(FENCE, 1)[0]
    # No fences: if the whole reply compiles, treat it as code.
    lines = reply.strip().splitlines()
    body = "\n".join(lines)
    try:
        compile(body, "cand.py", "exec")
        return body
    except SyntaxError:
        return ""
    except ValueError:
        return ""


def _clean(s):
    """Robustly clean a raw answer string."""
    s = s.strip()
    # Drop common prefix labels.
    for tag in ("ANSWER:", "Answer:", "answer:", "Final answer:", "Final Answer:"):
        if tag in s:
            s = s.split(tag, 1)[1]
    s = s.strip().strip("`").strip()
    # Take the last non-empty line.
    lines = [l.strip() for l in s.splitlines() if l.strip()]
    if lines:
        s = lines[-1]
    s = s.strip()
    # Strip wrapping punctuation/quotes.
    s = s.strip(" .;*")
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1]
    return s.strip()


def _run_code(code, env):
    """Run generated code and return a cleaned answer or None."""
    if not code or not code.strip():
        return None
    try:
        run = env.python(code)
    except Exception:
        return None
    out = run.get("stdout", "") or ""
    err = run.get("stderr", "") or ""
    if not out.strip():
        return None
    if err and not out.strip():
        return None
    ans = _clean(out)
    return ans or None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: have the small model write a computing program; run it.
    try:
        reply = env.small(CODE_PROMPT.format(task=task), max_tokens=400)
        ans = _run_code(_code(reply), env)
        if ans is not None:
            return ans
    except Exception:
        pass
    # Attempt 2: a second, differently-phrased code request.
    try:
        reply = env.small(CODE_PROMPT2.format(task=task), max_tokens=400)
        ans = _run_code(_code(reply), env)
        if ans is not None:
            return ans
    except Exception:
        pass
    # Attempt 3: ask for the answer directly.
    try:
        reply = env.small(ANSWER_PROMPT.format(task=task), max_tokens=400)
        ans = _clean(reply)
        if ans:
            return ans
    except Exception:
        pass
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
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Notes on the environment: env.small is weak at arithmetic and spelling but decent at writing "
        "short Python programs; env.python runs a program (standard library only, 4s). The current strategy: "
        "up to two attempts at getting env.small to write a program that computes and prints the answer "
        "(run with env.python), then fall back to asking env.small for the answer directly. "
        "Improve this strategy: better prompts, better code extraction, better fallbacks, more robust "
        "answer cleaning. Keep solve() within its budget of at most 3 env.small calls per task.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
