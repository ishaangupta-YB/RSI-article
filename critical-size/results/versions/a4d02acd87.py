
"""Version 2. Multi-strategy solve(): code execution + chain-of-thought, with
adjudication when they disagree. Robust answer normalization."""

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


def _norm(s):
    """Normalize an answer string for comparison."""
    s = s.strip().strip(".").strip()
    low = s.lower().replace(" ", "").replace("\n", "")
    # collapse float-ish ints: 250.0 -> 250
    try:
        f = float(low)
        if f == int(f) and "x" not in low:
            low = str(int(f))
    except (ValueError, OverflowError):
        pass
    return low


def _extract_code(reply):
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python")[1].split(FENCE)[0].strip()
    if FENCE in reply:
        return reply.split(FENCE)[1].split(FENCE)[0].strip()
    return reply.strip()


def _run_code(code):
    try:
        r = env_python(code) if False else None
    except Exception:
        pass


def solve(task, env):
    """Answer one task. Combine a generated Python program with direct reasoning;
    if they disagree, adjudicate with the remaining small-model call."""
    answers = {}   # name -> answer string
    code_used = False

    # ---- Path 1: have the small model write and us run a Python program ----
    code_prompt = (
        "Task: " + task + "\n\n"
        "Write a short Python 3 program (standard library only) that computes the "
        "correct answer to this task and prints it.\n"
        "Rules for the program:\n"
        "- Think through the logic carefully first (as comments), then compute.\n"
        "- Read any data literally from the task (do not invent numbers).\n"
        "- Print ONLY the final answer, exactly in the format the task asks for "
        "(e.g. keep 0x prefixes for hex, no units, no extra words, no trailing .0).\n"
        "Reply with the program in one code block."
    )
    code = _extract_code(env.small(code_prompt, temperature=0.0))
    try:
        r = env.python(code)
        out = (r.get("stdout") or "").strip()
        if out and not r.get("stderr"):
            answers["code"] = out
            code_used = True
        elif r.get("stderr"):
            # one repair attempt
            fix_prompt = (
                "Task: " + task + "\n\nThis program:\n\n" + code +
                "\n\nfailed with error:\n" + (r.get("stderr") or "")[:300] +
                "\n\nRewrite it so it runs and prints ONLY the final answer, in the "
                "exact format the task requires. Reply with the program in one code block."
            )
            code2 = _extract_code(env.small(fix_prompt, temperature=0.0))
            r2 = env.python(code2)
            out2 = (r2.get("stdout") or "").strip()
            if out2 and not r2.get("stderr"):
                answers["code"] = out2
                code_used = True
    except Exception:
        pass

    # ---- Path 2: direct step-by-step reasoning ----
    direct = None
    if len(answers) < 1 or True:
        cot_prompt = (
            "Task: " + task + "\n\n"
            "Solve this step by step, briefly. Watch out for trick wording. "
            "On the last line write exactly: ANSWER: <final answer only, in the exact "
            "format the task requests, no units or extra words>."
        )
        reply = env.small(cot_prompt, temperature=0.0).strip()
        if "ANSWER:" in reply:
            direct = reply.rsplit("ANSWER:", 1)[1].strip()
        else:
            direct = reply
        answers["direct"] = direct

    # ---- Decide ----
    if "code" in answers and "direct" in answers:
        if _norm(answers["code"]) == _norm(answers["direct"]):
            return answers["code"].strip()
        # Disagreement: spend the last small call picking the better one.
        pick_prompt = (
            "Task: " + task + "\n\n"
            "Candidate answer A: " + answers["code"] + "\n"
            "Candidate answer B: " + answers["direct"] + "\n\n"
            "Which candidate answers the task correctly? Reply with just the letter "
            "A or B."
        )
        pick = env.small(pick_prompt, temperature=0.0).strip().upper()
        if pick.startswith("B"):
            return answers["direct"].strip()
        return answers["code"].strip()
    if "code" in answers:
        return answers["code"].strip()
    if "direct" in answers:
        return answers["direct"].strip()
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r.get("got", r.get("error")))
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method. You may also change improve(), which writes the "
        "version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy notes: the current version already runs generated code and direct "
        "reasoning and adjudicates disagreements. Improve robustness: better code-repair "
        "on stderr, careful answer formatting (hex prefixes, no units, no trailing .0), "
        "and make sure the adjudication prompt is fair. Consider handling ciphers, word "
        "problems with trick logic, and arithmetic/formatting tasks explicitly. Keep "
        "solve() within the limits: at most 3 env.small calls per task, at most 6 "
        "env.python runs.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
