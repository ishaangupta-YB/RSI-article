
"""Version 2, self-improved. solve() writes two independent programs, votes, and repairs."""

FENCE = "`" * 3

PROGRAM_PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to the task below and prints exactly the final answer and nothing else.\n"
    "Rules:\n"
    "- Put every number, word and piece of data from the task into the code as "
    "explicit data (variables, lists). Never do arithmetic in your head and never "
    "hardcode a value you calculated yourself; the program must compute it.\n"
    "- Use exact arithmetic (integers, fractions, math.comb) where possible.\n"
    "- Print the answer in the EXACT format the task requests:\n"
    "  * hexadecimal -> use hex(value) so it starts with 0x\n"
    "  * a decimal or probability -> print round(value, 10)\n"
    "  * a comma-separated list -> match its punctuation and spacing exactly\n"
    "  * a word or phrase -> print exactly that word or phrase\n"
    "- No explanations, no labels: the last line of stdout must be only the answer.\n\n"
    "TASK: {task}\n\n"
    "Reply with only one ```python code block containing the program."
)

SECOND_PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to the task below and prints exactly the final answer and nothing else. Solve it "
    "carefully and independently: restate the needed steps as comments, then implement "
    "them with exact arithmetic. Put all data from the task into the code explicitly. "
    "Match the exact output format the task requests (0x for hex, round(x, 10) for "
    "decimals, exact punctuation for lists).\n\n"
    "TASK: {task}\n\n"
    "Reply with only one ```python code block containing the program."
)

FIX_PROMPT = (
    "Your program for the task below failed or gave a wrong-looking result.\n"
    "TASK: {task}\n\nPROGRAM:\n{code}\n\nSTDOUT:\n{out}\nSTDERR:\n{err}\n\n"
    "Write a corrected short Python 3 program that computes the answer (do not "
    "hardcode it) and prints only the final answer in the exact format requested. "
    "Reply with only one ```python code block."
)

DIRECT_PROMPT = (
    "Answer the task below. Reply with only the final answer, nothing else.\n\nTASK: {task}"
)


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Extract a python code block from a reply (whole block if unterminated)."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        return reply.strip()
    first = parts[0]
    if FENCE in first:
        return first.split(FENCE, 1)[0]
    return first.strip()


def clean_answer(text):
    """Trim program stdout down to a likely answer line."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else text.strip()


def loose(s):
    """Normalised form used only for comparing two candidate answers."""
    return "".join(s.strip().lower().split())


def run_program(env, code):
    """Run a candidate program; return its cleaned answer or None."""
    try:
        run = env.python(code)
    except Exception:
        return None
    out, err = run.get("stdout", ""), run.get("stderr", "")
    if err.strip() or not out.strip():
        return None
    return clean_answer(out)


def solve(task, env):
    """Answer one task: write a program, cross-check with a second program, repair."""
    # Quick special case: spell a word backward.
    words = task.split()
    if words and words[0] == "Spell" and "backward" in task and "->" in task:
        target = words[-1].strip("?.!:\"'")
        if target and target.lower() not in ("this", "word", "backward"):
            return target[::-1]

    # First attempt: an independent program.
    code1 = extract_code(env.small(PROGRAM_PROMPT.format(task=task), max_tokens=400))
    a1 = run_program(env, code1)

    # Second attempt: repair if the first failed, otherwise an independent second opinion.
    if a1 is None:
        fix = FIX_PROMPT.format(task=task, code=code1,
                                out="", err="(the program crashed or printed nothing)")
        code2 = extract_code(env.small(fix, max_tokens=400))
    else:
        code2 = extract_code(env.small(SECOND_PROMPT.format(task=task),
                                       temperature=0.4, max_tokens=400))
    a2 = run_program(env, code2)

    # Agreement is a strong signal.
    if a1 is not None and a2 is not None:
        if loose(a1) == loose(a2):
            return a1
        # They disagree; prefer the more specific (longer) rendering of the same value.
        return a1 if len(a1) >= len(a2) else a2
    if a1 is not None:
        return a1
    if a2 is not None:
        return a2

    # Last resort: ask the small model directly.
    direct = env.small(DIRECT_PROMPT.format(task=task), max_tokens=100)
    return direct.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) +
        "\nGOT: " + str(r["got"]) + ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong
    )
    base = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method (robust prompting, cross-checking, repair, "
        "formatting), not specific answers.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    best = source
    best_score = report["score"]
    for attempt in range(2):
        prompt = base if attempt == 0 else (
            base + "\n\nThe previous candidate scored " + str(best_score) +
            " which is not better than the current file. Try a different, more general "
            "improvement (e.g. better verification or formatting handling)."
        )
        try:
            candidate = extract(env.big(prompt))
            rep = env.trial(candidate)
        except Exception:
            continue
        if rep["score"] > best_score:
            best, best_score = candidate, rep["score"]
            base = prompt
        if best_score >= 0.95:
            break
    return best
