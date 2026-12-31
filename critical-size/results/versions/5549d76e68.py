
"""Version 2: solve() leads with a computed answer: it asks the small model to
write a Python program, runs it, and retries the program (with the error) if it
fails. It still asks for a direct answer and arbitrates disagreements with a
third small-model call, but treats numeric candidates as equal when they only
differ in formatting, and pushes the program prompt toward literal computation
(including text/list tasks) and exact output formatting. improve() now
validates each candidate rewrite with env.trial and keeps the best one."""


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


def _numeric(s):
    s = s.strip().strip(".").replace(",", "").replace("$", "").replace("%", "")
    try:
        float(s)
        return True
    except (ValueError, IndexError):
        return False


def _num_eq(a, b):
    """True if two strings represent the same number (ignoring formatting)."""
    try:
        return abs(float(a.replace(",", "").replace("$", "").replace("%", "").strip())
                   - float(b.replace(",", "").replace("$", "").replace("%", "").strip())) < 1e-9
    except (ValueError, IndexError):
        return False


def _same(a, b):
    if a == b: return True
    if _numeric(a) and _numeric(b) and _num_eq(a, b): return True
    return False


_PROG_PROMPT = (
    "Write a complete Python 3 program (standard library only) that computes the "
    "answer to the task below and prints ONLY the final answer on one line -- no "
    "explanation, no label, no units unless the task explicitly asks for them, and "
    "exactly the format the task requests (e.g. a comma-separated list, a plain "
    "number, a word).\n\n"
    "Solve it by actually computing in code, never by hard-coding a guess:\n"
    "- For counting/search puzzles, enumerate or brute-force the whole space.\n"
    "- For word/list/text tasks (reversing, sorting, transforming), manipulate the "
    "given text literally with string/list operations.\n"
    "- For numbers use exact arithmetic: int, fractions.Fraction, decimal; avoid "
    "floating point. For base conversions use int(x, base) and repeated division.\n"
    "- If the task is a word problem with arithmetic, translate each sentence "
    "into the corresponding operation step by step in code.\n\n"
    "TASK:\n"
)


def _run_program(code, env):
    run = env.python(code)
    out = (run.get("stdout") or "").strip()
    err = (run.get("stderr") or "").strip()
    if out and not err:
        return out.splitlines()[-1].strip()
    return None


def solve(task, env):
    """Answer one task: compute it with a generated program, compare with the
    small model's direct answer, and arbitrate any disagreement."""
    py_ans = None
    prog_code = None
    prog_err = None
    try:
        prog = env.small(_PROG_PROMPT + task, temperature=0.0, max_tokens=400)
        prog_code = _code_from_reply(prog)
        if prog_code.strip():
            py_ans = _run_program(prog_code, env)
            if py_ans is None:
                run = env.python(prog_code)
                prog_err = (run.get("stderr") or "no output")[:300]
    except Exception:
        py_ans = None

    if py_ans is None:
        # The program failed: spend the remaining calls on a direct answer and
        # one repaired program attempt.
        direct = ""
        try:
            direct = env.small(
                task + "\n\nReply with only the final answer, nothing else.",
                temperature=0.0, max_tokens=400,
            ).strip().rstrip(".").strip("'\"")
        except Exception:
            pass
        if prog_code:
            try:
                retry = env.small(
                    "The program below was meant to answer a task but failed.\n\n"
                    "ERROR/PROBLEM:\n" + (prog_err or "it printed nothing") +
                    "\n\nPROGRAM:\n" + FENCE + "python\n" + prog_code + "\n" + FENCE +
                    "\n\nRewrite it so it runs and prints ONLY the final answer "
                    "on one line, in the format the task requests.\n\nTASK:\n" + task,
                    temperature=0.0, max_tokens=400,
                )
                code2 = _code_from_reply(retry)
                if code2.strip():
                    py_ans = _run_program(code2, env)
            except Exception:
                py_ans = None
        if py_ans is None or not py_ans:
            return direct
        return py_ans

    # The program ran cleanly. Get a direct answer to cross-check it.
    direct = ""
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0, max_tokens=400,
        ).strip().rstrip(".").strip("'\"")
    except Exception:
        pass

    if not direct or _same(direct, py_ans):
        return py_ans

    # Disagreement: one arbitration call, asked to actually work it out.
    try:
        verdict = env.small(
            "TASK:\n" + task +
            "\n\nCandidate answer A: " + py_ans +
            "\nCandidate answer B: " + direct +
            "\n\nSolve the task yourself carefully step by step, then decide "
            "which candidate (if either) is correct.\n"
            "Reply with ONLY the correct final answer, in exactly the format "
            "the task requests, nothing else.",
            temperature=0.0, max_tokens=400,
        ).strip().rstrip(".").strip("'\"")
    except Exception:
        verdict = ""

    if _same(verdict, py_ans):
        return py_ans
    if _same(verdict, direct):
        return direct
    if verdict and not _numeric(py_ans):
        # For non-numeric answers a third option from careful reasoning is
        # worth trusting; for numbers, trust the computed result.
        return verdict
    return py_ans


def improve(source, report, env):
    """Write a better version of this file, validate it with env.trial, and
    return the best candidate's complete source code as a string."""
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
        "IMPORTANT: the current solve() already (1) asks the small model to write a "
        "Python program that is run with env.python to compute the answer (with one "
        "error-reporting retry), (2) asks it for a direct answer, and (3) uses a third "
        "small-model call to arbitrate disagreements. Respect the tool limits: at most "
        "3 env.small calls and 6 env.python runs per task. Preserve and refine this "
        "strategy rather than replacing it with a plain call to env.small. Consider: "
        "better prompts, better answer extraction/formatting (exact match to the "
        "expected format), and handling non-math tasks.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )

    best_src, best_score = source, report["score"]
    for _ in range(2):
        try:
            cand = extract(env.big(prompt))
        except Exception:
            break
        if not cand or cand == best_src:
            break
        try:
            rep = env.trial(cand)
            if rep["score"] > best_score:
                best_src, best_score = cand, rep["score"]
                break
        except Exception:
            continue

    return best_src
