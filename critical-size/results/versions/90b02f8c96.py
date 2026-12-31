
"""Version 2: stronger answer extraction and formatting. solve() asks the small
model for a reasoning-then-ANSWER: reply, writes/runs a Python program, and
arbitrates — but every candidate answer is cleaned (prefixes like
'Candidate answer A:' stripped, last line taken) so arbitration text never
leaks into the returned answer. improve() keeps the repair loop."""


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


def clean(ans):
    """Normalize a candidate answer to just the final answer text."""
    if ans is None:
        return ""
    a = str(ans).strip()
    # Drop leaked prompt scaffolding.
    for pref in ("Candidate answer A:", "Candidate answer B:", "Candidate answer:",
                 "Answer:", "ANSWER:", "Final answer:", "Final Answer:"):
        if a.startswith(pref):
            a = a[len(pref):].strip()
    # Prefer an explicit ANSWER: marker anywhere.
    if "ANSWER:" in a:
        a = a.split("ANSWER:")[-1].strip()
    lines = [l.strip() for l in a.splitlines() if l.strip()]
    if not lines:
        return ""
    a = lines[-1]
    a = a.strip().strip('"').strip("'")
    if a.endswith(".") and len(a) > 1 and not a[:-1].isdigit():
        pass  # keep sentences intact otherwise
    return a.strip()


def _numeric(s):
    s = s.strip().rstrip(".").replace(",", "").replace("$", "").replace("%", "")
    try:
        float(s)
        return True
    except ValueError:
        return False


def solve(task, env):
    """Answer one task: direct answer + computed answer, then arbitrate."""
    direct = ""
    try:
        raw = env.small(
            "Answer the task below.\n"
            "First think briefly if needed, then on the LAST line write exactly:\n"
            "ANSWER: <the final answer only>\n"
            "The final answer must be in the exact form the task asks for "
            "(a single word, a number without units, a comma-separated list, etc.).\n\n"
            "TASK:\n" + task,
            temperature=0.0, max_tokens=400,
        )
        direct = clean(raw)
    except Exception:
        direct = ""

    py_ans = None
    try:
        prog = env.small(
            "Write a complete Python 3 program (standard library only) that computes "
            "the answer to the task below and prints ONLY the final answer on one line: "
            "no explanation, no labels, no units unless the task asks for them.\n\n"
            "Prefer exact computation: enumerate or brute-force when the space is "
            "small; use the fractions module for probabilities; use integer/exact "
            "arithmetic rather than floating point when the answer is a number.\n\n"
            "TASK:\n" + task,
            temperature=0.0, max_tokens=400,
        )
        code = _code_from_reply(prog)
        if code.strip():
            run = env.python(code)
            out = (run.get("stdout") or "").strip()
            if out and not (run.get("stderr") or "").strip():
                py_ans = clean(out.splitlines()[-1])
    except Exception:
        py_ans = None

    if py_ans is None or not py_ans:
        return direct
    if not direct:
        return py_ans
    if direct == py_ans:
        return py_ans

    try:
        verdict = clean(env.small(
            "TASK:\n" + task +
            "\n\nTwo candidate answers were proposed: A = \"" + py_ans +
            "\" and B = \"" + direct + "\".\n"
            "Work out the correct answer yourself, then reply with ONLY the correct "
            "final answer in the exact form the task requests, nothing else.",
            temperature=0.0, max_tokens=400,
        ))
    except Exception:
        verdict = ""

    if verdict == direct:
        return direct
    if verdict == py_ans:
        return py_ans
    if verdict and verdict not in (py_ans, direct):
        # A genuinely new answer: trust it for non-numeric answers where the
        # computed path is unlikely to apply anyway.
        if not _numeric(py_ans):
            return verdict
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
        "IMPORTANT: the current solve() (1) asks the small model for a direct answer "
        "with an explicit 'ANSWER:' marker, (2) asks it to write a Python program that "
        "is run with env.python to compute the answer, and (3) uses a third small-model "
        "call to arbitrate. It also has a clean() helper that strips leaked prefixes "
        "(e.g. 'Candidate answer A:') and takes the last line. Preserve and refine this "
        "strategy rather than replacing it with a plain call to env.small. Consider: "
        "better prompts, better answer extraction/formatting (exact match to the "
        "expected format, no units, lists formatted as asked), retrying failed "
        "programs, and handling non-math tasks like relationship words and word "
        "manipulation.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
