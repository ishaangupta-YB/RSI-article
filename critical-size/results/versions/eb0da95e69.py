
"""Version 2: solve() still pairs a computed answer (Python written by the small
model and run) with a direct answer, but now: the program prompt explicitly
covers word/list/cipher/text tasks, failed programs get one repair retry,
direct answers are cleaned to their final line, and arbitration compares
normalized answers. improve() preserves the strategy and asks for targeted fixes."""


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


def _code_from_reply(text):
    """Pull Python source out of a model reply (fenced or bare)."""
    if FENCE + "python" in text:
        chunks = []
        rest = text
        while FENCE + "python" in rest:
            rest = rest.split(FENCE + "python", 1)[1]
            if FENCE in rest:
                chunks.append(rest.split(FENCE, 1)[0])
                rest = rest.split(FENCE, 1)[1]
            else:
                chunks.append(rest)
                break
        return "\n\n".join(c for c in chunks if c.strip())
    return text


def _clean_line(s):
    """Reduce a model reply to its most likely final-answer line."""
    s = s.strip()
    if not s:
        return ""
    lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
    if not lines:
        return ""
    # Drop meta lines like "Candidate answer A: ..." or "Final answer:"
    lines = [ln for ln in lines if not ln.lower().startswith("candidate")]
    ans = lines[-1]
    for pre in ("final answer:", "answer:", "the answer is"):
        low = ans.lower()
        if low.startswith(pre):
            ans = ans[len(pre):].strip()
    return ans.strip().strip('"').strip()


WRITER = (
    "Write a complete Python 3 program (standard library only) that computes the "
    "answer to the task below and prints ONLY the final answer on one line: no "
    "explanation, no labels, no extra units unless the task explicitly asks for them.\n\n"
    "Guidelines:\n"
    "- Prefer exact computation: brute-force or enumerate when the space is small; "
    "use the fractions module for probabilities; use int arithmetic, not floats.\n"
    "- This applies to WORD AND LIST TASKS TOO. If the task asks to reverse, sort, "
    "spell backwards, unscramble, encrypt or decrypt text, or reorder words, write "
    "a program that does the transformation directly with string/list operations "
    "and prints the result. For a Caesar cipher, decrypt by trying all 26 shifts "
    "if the shift is not given.\n"
    "- Match the exact output format the task requests (commas, spacing, units, "
    "capitalization).\n"
    "- Print the answer with print(), nothing else.\n\n"
    "TASK:\n"
)

REPAIR = (
    "The following Python program was meant to answer a task but failed.\n\n"
    "TASK:\n{task}\n\nPROGRAM:\n{code}\n\nERROR:\n{err}\n\n"
    "Rewrite the complete corrected program. Same rules: standard library only, "
    "print ONLY the final answer on one line. Reply with the program in one "
    + FENCE + "python code block."
)


def _numeric(s):
    s = s.strip().lstrip("£$€").rstrip("%").replace(",", "")
    try:
        float(s)
        return True
    except ValueError:
        return False


def _norm(s):
    """Normalize a candidate answer for comparison."""
    t = " ".join(s.strip().strip(".").lower().split())
    if _numeric(t):
        t = t.lstrip("£$€").rstrip("%").replace(",", "")
        try:
            f = float(t)
            if f == int(f):
                t = str(int(f))
        except ValueError:
            pass
    return t


def _run_code(code, env):
    run = env.python(code)
    out = (run.get("stdout") or "").strip()
    err = (run.get("stderr") or "").strip()
    if out and not err:
        return _clean_line(out.splitlines()[-1]), None
    return None, (err or "no output")


def solve(task, env):
    """Answer one task: computed answer + direct answer, then arbitrate."""
    direct = ""
    try:
        direct = _clean_line(env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0, max_tokens=400,
        ))
    except Exception:
        pass

    py_ans = None
    try:
        prog = env.small(WRITER + task, temperature=0.0, max_tokens=400)
        code = _code_from_reply(prog)
        if code.strip():
            py_ans, err = _run_code(code, env)
            if py_ans is None:
                # One repair retry.
                fix = env.small(
                    REPAIR.format(task=task, code=code, err=str(err)[:400]),
                    temperature=0.0, max_tokens=400,
                )
                code2 = _code_from_reply(fix)
                if code2.strip():
                    py_ans, _ = _run_code(code2, env)
    except Exception:
        py_ans = None

    if not py_ans:
        return direct
    if not direct:
        return py_ans
    if _norm(direct) == _norm(py_ans):
        return py_ans

    try:
        verdict = _clean_line(env.small(
            "TASK:\n" + task +
            "\n\nCandidate answer A: " + py_ans +
            "\nCandidate answer B: " + direct +
            "\n\nWork out the correct answer carefully step by step, then reply "
            "with ONLY the correct final answer, nothing else.",
            temperature=0.0, max_tokens=400,
        ))
    except Exception:
        verdict = ""

    if verdict:
        if _norm(verdict) == _norm(direct):
            return direct
        if _norm(verdict) == _norm(py_ans):
            return py_ans
        if _norm(verdict) not in (_norm(py_ans), _norm(direct)):
            # A third option: trust it for non-numeric answers where the
            # program is unlikely to have captured the intent.
            if not _numeric(py_ans):
                return verdict

    # Default: trust the computed answer when numeric, else the direct one.
    return py_ans if _numeric(py_ans) else direct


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
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        "IMPORTANT: the current solve() already (1) asks the small model for a direct "
        "answer, (2) asks it to write a Python program that is run with env.python to "
        "compute the answer (including text/list/cipher tasks), with one repair retry "
        "on failure, and (3) uses a third small-model call to arbitrate between the two "
        "candidates, comparing answers after normalization. Preserve and refine this "
        "strategy rather than replacing it with a plain call to env.small. Look at the "
        "specific failures below and fix the general weakness each reveals (prompt "
        "wording, output formatting, answer extraction, arbitration rules).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
