
"""Version 1: program-first solving with careful reasoning fallback."""


FENCE = "`" * 3
import re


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


def first_block(reply):
    """Return the first compilable ```python block in a reply, or None."""
    parts = reply.split(FENCE + "python")[1:]
    for p in parts:
        b = p.split(FENCE, 1)[0]
        try:
            compile(b, "prog.py", "exec")
        except (SyntaxError, ValueError):
            continue
        return b
    return None


def final_answer(text):
    """Pull the final answer out of a reasoning reply."""
    t = text.strip()
    idx = t.lower().rfind("final:")
    if idx != -1:
        rest = t[idx + len("final:"):].strip()
        lines = [l.strip() for l in rest.splitlines() if l.strip()]
        t = lines[0] if lines else ""
    else:
        lines = [l.strip() for l in t.splitlines() if l.strip()]
        t = lines[-1] if lines else t
        m = re.match(r"(?i)^(?:the\s+)?(?:final\s+)?answer\s*(?:is)?\s*[:\-]?\s*(.*)$", t)
        if m and m.group(1).strip():
            t = m.group(1).strip()
    t = t.replace("**", "").strip().strip('"').strip("'").strip()
    return t


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt1 = (
        "You are a careful solver. Task:\n\n" + task + "\n\n"
        "Choose the best method:\n"
        "1) If a short Python program (standard library only) can compute the answer from values stated in the task "
        "(arithmetic, hex/binary conversion, counting bits, counting letters or words in given text, dates, sorting, "
        "parsing numbers, string processing), reply with exactly ONE " + FENCE + "python code block containing a "
        "complete program that prints exactly one line: the final answer in the exact format the task requests "
        "(e.g. a plain integer, or hex like -0x1f if it asks for hex). Embed all needed values as literals.\n"
        "2) Otherwise reply with brief step-by-step reasoning and end with a line 'FINAL: <answer>' "
        "where <answer> is only the final answer in the exact format requested.\n"
        "Reply with nothing else."
    )
    reply = env.small(prompt1, max_tokens=400)

    code = first_block(reply)
    if code is None:
        a = final_answer(reply)
        if a and "final:" in reply.lower():
            return a
    else:
        try:
            r = env.python(code)
        except Exception:
            r = {"stdout": "", "stderr": "run failed"}
        out = (r.get("stdout") or "").strip()
        if out:
            return out.splitlines()[-1].strip()[:300]
        err = (r.get("stderr") or "no output")[:300]
        fix = env.small(
            "A Python program was written to solve this task:\n\nTask:\n" + task +
            "\n\nProgram:\n" + FENCE + "python\n" + code + "\n" + FENCE +
            "\n\nIt failed or printed nothing. Error:\n" + err +
            "\n\nReply with exactly ONE fixed " + FENCE + "python code block, complete and runnable, "
            "that prints exactly one line: the final answer in the exact format the task requests."
        )
        code2 = first_block(fix)
        if code2 is not None:
            try:
                r2 = env.python(code2)
            except Exception:
                r2 = {"stdout": "", "stderr": ""}
            out2 = (r2.get("stdout") or "").strip()
            if out2:
                return out2.splitlines()[-1].strip()[:300]

    ans = env.small(
        "Task:\n" + task +
        "\n\nSolve it with careful step-by-step reasoning. Be literal and precise; check each step; "
        "read the question twice. End your reply with a line 'FINAL: <answer>' where <answer> is only "
        "the final answer, in the exact format the task asks for (for example a plain number, or hex like 0x1f)."
    )
    a = final_answer(ans)
    if a:
        return a
    return reply.strip()[:300]


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Keep the general strategy of solve() (have the small model either write a runnable Python program that prints the answer, "
        "or reason step by step and end with 'FINAL: <answer>'), but fix whatever the failures below reveal.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
