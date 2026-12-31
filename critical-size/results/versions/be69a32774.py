
"""Version 1: solve tasks by having the small model write a Python program, then run it."""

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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: ask the small model to write a Python program that computes
    # and prints the final answer, then run it. This handles arithmetic,
    # counting, probability, string manipulation, etc. much better than
    # asking the small model to answer directly.
    prog_prompt = (
        "Write a short Python program (standard library only) that reads nothing from input\n"
        "and computes the answer to the following task, printing ONLY the final answer\n"
        "with print(). No explanation, no extra text. Keep it simple and correct.\n\n"
        "TASK: " + task + "\n\n"
        "Reply with only one " + FENCE + "python code block containing the program."
    )
    reply = env.small(prog_prompt, temperature=0.0, max_tokens=400)
    code = None
    if FENCE + "python" in reply:
        part = reply.split(FENCE + "python", 1)[1]
        code = part.split(FENCE, 1)[0]
    elif FENCE in reply:
        part = reply.split(FENCE, 1)[1]
        code = part.split(FENCE, 1)[0]
    else:
        code = reply
    if code:
        code = code.strip()
        if code:
            try:
                run = env.python(code)
                out = run.get("stdout", "").strip()
                err = run.get("stderr", "").strip()
                if out:
                    lines = [l.strip() for l in out.splitlines() if l.strip()]
                    if lines:
                        return lines[-1]
                # Program ran but printed nothing or errored: try fixing once.
                if err:
                    fix_prompt = (
                        "This Python program failed with an error. Fix it and reply with only one "
                        + FENCE + "python code block containing the corrected program.\n\nPROGRAM:\n"
                        + code + "\n\nERROR:\n" + err[:300] + "\n\nTASK: " + task
                    )
                    fix = env.small(fix_prompt, temperature=0.0, max_tokens=400)
                    if FENCE + "python" in fix:
                        fc = fix.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
                    else:
                        fc = fix.strip()
                    try:
                        run2 = env.python(fc.strip())
                        out2 = run2.get("stdout", "").strip()
                        if out2:
                            lines = [l.strip() for l in out2.splitlines() if l.strip()]
                            if lines:
                                return lines[-1]
                    except Exception:
                        pass
            except Exception:
                pass
    # Fallback: answer directly with the small model.
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=400)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "solve() must use env.small (at most 3 calls, max 400 tokens each) and may use env.python (at most 6 runs, 4s each, stdlib only).\n"
        "A good general method: have env.small write a Python program that computes and prints the answer, run it with env.python, "
        "and return the last non-empty line of stdout; fall back to answering directly if that fails.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
