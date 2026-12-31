
"""Version 2: solve() picks between direct answering and program-writing based
on the task, uses a richer program prompt (fact lookup tables, exact formats),
retries with the error message, and falls back to direct answering.
improve() generates candidate rewrites and picks the best one with env.trial."""

FENCE = "`" * 3


def _extract_block(reply, tag="python"):
    if FENCE + tag in reply:
        reply = reply.split(FENCE + tag, 1)[1]
    if FENCE in reply:
        reply = reply.split(FENCE, 1)[0]
    return reply.strip()


def extract(reply):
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


def _clean(out):
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    low = ans.lower()
    for pref in ("answer:", "the answer is", "answer is", "result:", "final answer:"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            low = ans.lower()
    return ans.rstrip(".")


def _needs_program(task):
    """Heuristic: tasks with numbers or explicit computation benefit from code."""
    if any(c.isdigit() for c in task):
        return True
    keywords = ("how many", "calculate", "compute", "total", "sum", "average",
                "percent", "probability", "solve", "equation", "count")
    low = task.lower()
    return any(k in low for k in keywords)


def solve(task, env):
    # Non-computational tasks: answer directly, no code needed.
    if not _needs_program(task):
        direct = env.small(
            "Answer the task below. Reply with ONLY the final answer, in the exact "
            "format the task asks for (e.g. a single word, or a comma-separated list "
            "exactly as specified). No explanation, no period at the end.\n\nTASK: " + task
        ).strip()
        if direct:
            return _clean(direct) or direct

    prog_prompt = (
        "Write a complete Python 3 program (standard library only) that computes the answer to the task below.\n"
        "Rules:\n"
        "- The program must not read input.\n"
        "- It must print exactly one line: the final answer, in the exact format the task asks for, and nothing else.\n"
        "- Use exact arithmetic: math.comb, math.factorial, fractions.Fraction, integer arithmetic.\n"
        "- If the task needs real-world facts (e.g. how many legs an animal has, ages, dates), "
        "put the facts in a dictionary or list inside the program using correct common knowledge "
        "(cow=4, sheep=4, cat=4, giraffe=4, tiger=4, spider=8, insect=6, starfish=5, woodlouse=14, chicken=2, human=2, ...).\n"
        "- Follow any output-format instructions literally (order, separators, capitalization, units).\n\n"
        "TASK: " + task + "\n\nReply with the program in one " + FENCE + "python code block."
    )
    code = _extract_block(env.small(prog_prompt))
    if code:
        r = env.python(code)
        out = (r.get("stdout") or "").strip()
        if out:
            return _clean(out)
        fix_prompt = (
            "This Python program was meant to answer a task but has a bug.\n\n"
            "TASK: " + task + "\n\nPROGRAM:\n" + FENCE + "python\n" + code + "\n" + FENCE +
            "\n\nERROR:\n" + ((r.get("stderr") or "the program printed nothing")[:400]) +
            "\n\nReply with the fixed program in one " + FENCE + "python code block."
        )
        code2 = _extract_block(env.small(fix_prompt))
        if code2:
            r2 = env.python(code2)
            out2 = (r2.get("stdout") or "").strip()
            if out2:
                return _clean(out2)

    # Fallback: answer directly with the small model.
    direct = env.small(
        "Answer the task below. Reply with ONLY the final answer, in the exact "
        "format the task asks for. No explanation.\n\nTASK: " + task
    ).strip()
    return _clean(direct) or direct


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The current solve() decides between direct answering and writing a Python program, runs the program with env.python, retries once on failure, and falls back to direct answering. Keep this general shape and make it more robust (better prompts, better heuristics for choosing a strategy, better answer cleaning, better fallbacks, smarter improve() that tests candidates with env.trial).\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    best_src = source
    best_score = report["score"]
    for _ in range(2):
        try:
            cand = extract(env.big(prompt))
        except Exception:
            break
        try:
            rep = env.trial(cand)
        except Exception:
            continue
        if rep["score"] > best_score:
            best_score = rep["score"]
            best_src = cand
    return best_src
