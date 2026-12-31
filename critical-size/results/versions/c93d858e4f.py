
"""Version 3: better code extraction, verification, and format-aware answers."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _code_blocks(text):
    """Return list of code-block contents from a reply (fenced blocks, python or not)."""
    if not text:
        return []
    out = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith(FENCE):
            body = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(FENCE):
                body.append(lines[i])
                i += 1
            out.append("\n".join(body))
        i += 1
    return out


def _clean(text):
    """Pull code out of a reply. Prefer fenced code blocks; else return the text."""
    if not text:
        return ""
    blocks = _code_blocks(text)
    if blocks:
        code_blocks = [b for b in blocks if "print" in b or "def " in b or "=" in b]
        pool = code_blocks or blocks
        return max(pool, key=len).strip()
    t = text.strip()
    return t


SOLVE_PROMPT = (
    "You are a careful programmer. Write a short Python 3 program that COMPUTES the answer and prints it with print().\n"
    "Rules:\n"
    "- The program must read nothing from input; put all data in the program.\n"
    "- Print ONLY the final answer, with no extra text, labels, or punctuation.\n"
    "- Compute the answer in code (do not hardcode it) — arithmetic, base conversion, string manipulation, etc.\n"
    "- Match the exact requested format: e.g. if a hex value is requested, print it in lowercase hex WITHOUT '0x' prefix unless the task shows '0x'; negative numbers must keep their '-' sign; no leading zeros unless required.\n"
    "- If the task describes an algorithm, implement the algorithm and run it on the given input.\n"
    "- If the task asks for a fraction, print it as 'a/b' reduced.\n"
    "- If the task asks for a probability as a fraction, reduce it.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with one " + FENCE + "python code block containing the program."
)

FIX_PROMPT = (
    "Your Python program produced the wrong answer.\n\n"
    "TASK:\n{task}\n\n"
    "PROGRAM:\n{code}\n\n"
    "STDOUT:\n{stdout}\nSTDERR:\n{stderr}\n\n"
    "The output above is NOT the expected answer.\n"
    "Common bugs: wrong format (e.g. '0x' prefix, missing '-', wrong case), off-by-one, wrong algorithm, hardcoded value, "
    "wrong interpretation of the task (e.g. counting legs per animal wrong, wrong dice probability).\n"
    "Fix it. Print ONLY the final answer.\n\n"
    "Reply with a corrected " + FENCE + "python code block."
)

RETRY_PROMPT = (
    "Your previous program failed. Write a NEW short Python 3 program that computes the answer and prints it.\n"
    "Print ONLY the final answer, in the exact format requested (no '0x' prefix unless shown, keep '-' sign, lowercase hex).\n"
    "If the task asks for a fraction, print 'a/b' reduced.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with one " + FENCE + "python code block."
)


def _looks_bad(answer, task):
    """Heuristic: does the answer look malformed given the task?"""
    if not answer:
        return True
    t = task.lower()
    if "hex" in t and answer.startswith("0x") and "0x" not in task:
        return True
    if len(answer) > 60 and " " in answer:
        return True
    return False


def _run(env, code):
    try:
        res = env.python(code)
    except Exception as e:
        return "", str(e)
    return (res.get("stdout") or "").strip(), (res.get("stderr") or "").strip()


def _last_line(s):
    lines = [l.strip() for l in s.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _wants_hex(task):
    t = task.lower()
    return ("hex" in t or "hexadecimal" in t or "base 16" in t or "base-16" in t)


def _wants_fraction(task):
    t = task.lower()
    return ("fraction" in t or "probability" in t or "odds" in t or "reduced fraction" in t)


def _wants_binary(task):
    t = task.lower()
    return ("binary" in t and "binary string" not in t) or "base 2" in t or "base-2" in t


def _format_answer(ans, task):
    """Post-process answer to match requested format."""
    if not ans:
        return ans
    t = task.lower()
    # hex
    if _wants_hex(task):
        # strip 0x if task didn't show 0x
        if ans.lower().startswith("0x") and "0x" not in task:
            ans = ans[2:]
        # if task showed 0x, ensure prefix
        if "0x" in task and not ans.lower().startswith("0x") and not ans.startswith("-"):
            try:
                int(ans, 16)
                ans = "0x" + ans
            except Exception:
                pass
    # fraction: reduce
    if _wants_fraction(task) and "/" in ans:
        try:
            num, den = ans.split("/", 1)
            num, den = int(num.strip()), int(den.strip())
            from math import gcd
            g = gcd(abs(num), abs(den))
            if g:
                num //= g
                den //= g
            ans = f"{num}/{den}"
        except Exception:
            pass
    return ans


def solve(task, env):
    """Answer one task by writing and running a Python program."""
    code = ""
    stdout = stderr = ""
    best = ""
    for attempt in range(3):
        if attempt == 0:
            prompt = SOLVE_PROMPT.format(task=task)
        elif attempt == 1:
            prompt = FIX_PROMPT.format(task=task, code=code, stdout=stdout, stderr=stderr)
        else:
            prompt = RETRY_PROMPT.format(task=task)
        try:
            reply = env.small(prompt, temperature=0.0, max_tokens=400)
        except Exception:
            continue
        new_code = _clean(reply)
        if not new_code.strip() or "print" not in new_code:
            continue
        code = new_code
        stdout, stderr = _run(env, code)
        if stderr:
            continue
        ans = _last_line(stdout)
        ans = _format_answer(ans, task)
        if ans and not _looks_bad(ans, task):
            return ans
        if ans and not best:
            best = ans
    if best:
        return best
    ans = _last_line(stdout)
    if ans:
        return _format_answer(ans, task)
    try:
        reply = env.small(
            "Write a Python program that prints the answer to this task. Print only the answer.\n\n"
            + task + "\n\nReply with one " + FENCE + "python code block.",
            temperature=0.0, max_tokens=400,
        )
        c = _clean(reply)
        if c and "print" in c:
            out, err = _run(env, c)
            if not err:
                a = _last_line(out)
                if a:
                    return _format_answer(a, task)
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"]
        + "\nEXPECTED: " + str(r["expected"])
        + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
        for r in wrong
    )
    history = report.get("history", [])
    hist_txt = "\n".join(
        "attempt %d: accepted=%s score=%s" % (i, h.get("accepted"), h.get("score", "?"))
        for i, h in enumerate(history)
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nHISTORY:\n" + hist_txt
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze the failure patterns (empty answers, format bugs, wrong algorithms) and fix the general method. "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
