
"""Version 3: solve() writes and runs a Python program via the small model
(with retries and error feedback), then falls back to direct answering.
Prompts are much more explicit about output formatting and common task
patterns (base conversion, bit counting, ciphers, hex prefixes)."""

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
- It must COMPUTE the answer in code (arithmetic, string/list operations), not print a hardcoded guess. Encoding given data (numbers from the task) as literals is fine and encouraged.
- Print exactly one line with print(): ONLY the final answer, in exactly the format the task requests. No label, no explanation, no "Answer:", no sentence, no period at the end.
- Match the requested format EXACTLY:
  * If the task shows or requests a hexadecimal value like 0x... , print it WITH the 0x prefix (e.g. print(hex(x)) or print("0x%x" % x)).
  * If it asks for a number in another base, compute it: value = int(s, base) to parse, then repeatedly divmod to build digits (lowercase letters above 9). Print only the digit string.
  * If it asks how many 1 bits are set, print bin(x).count("1").
  * For Caesar/ROT ciphers: a DECRYPTION shift moves letters BACKWARD by the key (encode shifts forward). Try the shift that yields real English words. Print only the decrypted text, preserving case and spaces.
  * For probability/fractions, use the fractions module and print the exact value or decimal the task requests.
  * If the answer is a count, print an integer (no decimals).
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

Write a corrected complete Python 3 program. Same strict requirements: no input/stdin/argv, compute the answer in code, print exactly one line containing ONLY the final answer in the exact format requested (no label, no sentence, no explanation). Reply with one ```python code block.
"""

DIRECT_PROMPT = """Answer this task. Think step by step briefly, then give ONLY the final answer on the last line, in exactly the format requested (no explanation, no restating the question, no 'Answer:' prefix, no trailing period).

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
    bad = ("usage:", "traceback", "i cannot", "as an ai", "sorry", "in base",
           "converted", "equals", "is equal")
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
        lines = [l.strip().rstrip(".") for l in ans.strip().splitlines() if l.strip()]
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
