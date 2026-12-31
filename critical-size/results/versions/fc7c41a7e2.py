
"""Version 3: verify by self-check, better prompts, retry on bad output."""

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
    if not text:
        return ""
    blocks = _code_blocks(text)
    if blocks:
        code_blocks = [b for b in blocks if "print" in b or "def " in b or "=" in b]
        pool = code_blocks or blocks
        return max(pool, key=len).strip()
    return text.strip()


SOLVE_PROMPT = (
    "You are a careful programmer. Write a short Python 3 program that COMPUTES the answer and prints it with print().\n"
    "Rules:\n"
    "- The program reads nothing from input; put all data in the program.\n"
    "- Print ONLY the final answer, no extra text, labels, or punctuation.\n"
    "- Compute in code (do not hardcode). Use exact arithmetic (fractions.Fraction) for probability questions.\n"
    "- Match the exact requested format:\n"
    "  * hex: print lowercase hex WITH '0x' prefix if the task shows '0x' in examples, otherwise WITHOUT; keep '-' for negatives.\n"
    "  * fraction: print like 'a/b' reduced, or 'a' if denominator is 1.\n"
    "  * Caesar cipher: try all 26 shifts and pick the one that produces English words (e.g. contains 'THE','AND','IS','OF').\n"
    "  * graph/social puzzles: model people as nodes, friendships as edges, and count.\n"
    "  * dice probability: enumerate all outcomes with itertools.product and count successes / total, reduce with Fraction.\n"
    "- If the task describes an algorithm, implement it and run it on the given input.\n\n"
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
    "not reducing fractions, not trying all Caesar shifts, miscounting graph nodes.\n"
    "Fix it. Print ONLY the final answer.\n\n"
    "Reply with a corrected " + FENCE + "python code block."
)

RETRY_PROMPT = (
    "Your previous program failed. Write a NEW short Python 3 program that computes the answer and prints it.\n"
    "Print ONLY the final answer, in the exact format requested (no '0x' prefix unless shown, keep '-' sign, lowercase hex, reduced fraction).\n\n"
    "TASK:\n{task}\n\n"
    "Reply with one " + FENCE + "python code block."
)


def _looks_bad(answer, task):
    if not answer:
        return True
    t = task.lower()
    if "hex" in t and answer.startswith("0x") and "0x" not in task:
        return True
    if "hex" in t and "0x" in task and not answer.startswith(("0x", "-0x")) and not answer.lstrip("-").isdigit() is False:
        pass
    if len(answer) > 80 and " " in answer and "cipher" not in t and "decrypt" not in t:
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


def _format_hint(task, ans):
    """Post-process answer to match requested format."""
    t = task.lower()
    if "hex" in t:
        if "0x" in task:
            if not ans.startswith(("0x", "-0x")):
                try:
                    n = int(ans, 16) if not ans.lstrip("-").isdigit() else int(ans)
                    ans = ("-" if n < 0 else "") + "0x" + format(abs(n), "x")
                except Exception:
                    pass
        else:
            if ans.startswith(("0x", "-0x")):
                ans = ans.replace("0x", "")
    return ans


def solve(task, env):
    """Answer one task by writing and running a Python program."""
    code = ""
    stdout = stderr = ""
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
        ans = _format_hint(task, ans)
        if ans and not _looks_bad(ans, task):
            return ans
    ans = _format_hint(task, _last_line(stdout))
    if ans:
        return ans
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
                a = _format_hint(task, _last_line(out))
                if a:
                    return a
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
