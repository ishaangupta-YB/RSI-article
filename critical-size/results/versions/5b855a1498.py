
"""Version 3: solve() writes and runs a Python program via the small model
(with type-specific hints, retries with error feedback), then falls back to a
direct answer extracted from a FINAL: marker. improve() uses env.trial to
validate up to two candidate rewrites."""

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
- It must compute the answer in code, not just print a hardcoded guess (encoding given data as literals is fine and encouraged).
- Print exactly one line with print(): ONLY the final answer, in exactly the format the task requests (no label, no explanation, no 'Answer:').
- Standard library only.

Useful recipes:
- Dice / probability / counting outcomes: enumerate the full outcome space with itertools.product(range(1, sides+1), ...) and count. If a reduced fraction is requested, use fractions.Fraction and print it plainly, e.g. print(Fraction(...)) which prints like 331/816. If a percentage is requested, print the percentage.
- Caesar / substitution cipher decryption: if the shift is unknown, loop over all 26 shifts and pick the one whose output contains the most common English words (THE, AND, IS, OF, TO, LIFE, DAY). Print the decrypted text in the same case as the input.
- Base conversion: n = int(string, from_base); convert with repeated divmod to the target base (digits a=10, b=11, ...). Print the result string.
- Minimum swaps / greedy array problems: implement the exact algorithm (e.g. for alternating binary strings, compare against both '0101...' and '1010...' patterns and count mismatched positions / 2).
- Word/letter math: do it with strings and dicts, not by hand.

Task:
"""

RETRY_PROMPT = """The following Python program was an attempt to solve a task, but it failed.

Task:
{task}

Program:
{code}

Error:
{err}

Write a corrected complete Python 3 program. Same strict requirements: no input/stdin/argv, compute in code, print exactly one line containing only the final answer in the requested format. Reply with one ```python code block.
"""

DIRECT_PROMPT = """Answer this task. Think step by step briefly, then end your reply with a last line of the form:
FINAL: <the final answer only, exactly in the format requested, no explanation>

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
           "the answer is", "the probability of", "here is", "note:")
    if any(b in low for b in bad):
        return False
    # A final answer is rarely a full English sentence.
    words = ans.split()
    if len(words) > 12:
        return False
    return True


def _clean(ans):
    ans = ans.strip().strip("`").strip()
    lines = [l.strip() for l in ans.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _try_program(task, env, prompt):
    try:
        code = env.small(prompt, temperature=0.0, max_tokens=400)
        body = _extract_code(code)
        if not body.strip() or "print" not in body:
            return None
        out = env.python(body)
        ans = _clean(out.get("stdout") or "")
        if out.get("stderr"):
            return ("ERR", out.get("stderr")[:300], body)
        if _looks_sane(ans):
            return ("OK", ans, body)
        return ("ERR", "output did not look like a final answer: " + ans[:120], body)
    except Exception:
        return None


def _direct(task, env):
    try:
        ans = env.small(DIRECT_PROMPT + task, temperature=0.0, max_tokens=350)
        for line in reversed(ans.strip().splitlines()):
            line = line.strip()
            if line.upper().startswith("FINAL:"):
                return line[6:].strip()
        lines = [l.strip() for l in ans.strip().splitlines() if l.strip()]
        return lines[-1] if lines else ""
    except Exception:
        return ""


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
    # Attempt 3: ask the small model directly, read the FINAL: line.
    ans = _direct(task, env)
    if _looks_sane(ans):
        return ans
    # Last resort: any sane program output we saw.
    for r in results:
        if r[0] == "OK":
            return r[1]
    return ans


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
    best_score = report["score"]
    for attempt in range(2):
        try:
            if attempt == 1:
                prompt = prompt + ("\n\nProduce a DIFFERENT second candidate. Focus on making "
                                   "solve()'s prompts clearer and more general (the small model "
                                   "writes the code, so the prompts matter most).")
            new = extract(env.big(prompt))
            compile(new, "agent.py", "exec")
            if "def solve" not in new or "def improve" not in new:
                continue
            rep = env.trial(new)
            if rep["score"] > best_score:
                return new
            if rep["score"] >= best_score:
                best, best_score = new, rep["score"]
        except Exception:
            continue
    return best
