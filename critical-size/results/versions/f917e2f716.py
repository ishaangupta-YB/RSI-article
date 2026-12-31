
"""Version 2: solve() writes and runs a Python program per task, with repair and direct-answer fallbacks; better extraction and prompting."""

FENCE = "`" * 3


def _candidate_blocks(reply):
    """Return plausible code blocks from a reply, best first."""
    blocks = []
    if FENCE + "python" in reply:
        for part in reply.split(FENCE + "python")[1:]:
            blocks.append(part.split(FENCE, 1)[0])
    elif FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            blocks.append(parts[i])
    if not blocks:
        blocks = [reply]
    cleaned = []
    for b in blocks:
        b = b.strip()
        if b.startswith("python"):
            b = b[6:].lstrip()
        cleaned.append(b)
    return cleaned


def _extract_code(reply):
    """Return the first block that compiles, else the first block."""
    blocks = _candidate_blocks(reply)
    for b in blocks:
        try:
            compile(b, "task.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]


PROGRAM_PROMPT = (
    "Write a complete Python 3 program (standard library only, no file/network/"
    "subprocess access, no input()) that solves the task below.\n"
    "Rules:\n"
    "- The program must print exactly one line to stdout: the final answer, formatted "
    "exactly as the task requests (commas, spaces, 0x hex prefixes, minus signs, "
    "capitalization, singular/plural). No labels, no explanation, no trailing period.\n"
    "- Compute the answer with code whenever it is computational (math, counting, "
    "parsing, simulation, probability). Do not guess at arithmetic.\n"
    "- If the task is pure reasoning/knowledge (e.g. word relationships, definitions), "
    "the program may simply print the answer you worked out, but double-check it.\n"
    "- Print with print(...). Do not print anything else.\n\nTASK:\n"
)


def run_program(code, env):
    """Run the program; return the last non-empty stdout line, or None."""
    out = env.python(code)
    text = (out.get("stdout") or "").strip()
    if not text:
        return None
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = (
        PROGRAM_PROMPT + task
        + "\n\nReply with the program in one " + FENCE + "python code block and nothing else."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)

    if code and "print" in code:
        try:
            compile(code, "task.py", "exec")
            ans = run_program(code, env)
            if ans is not None:
                return ans
            # Repair attempt: show task + error to the small model.
            out = env.python(code)
            err = (out.get("stderr") or "the program printed nothing; make it print the final answer")[-400:]
            fix = env.small(
                "This Python program was meant to solve the task below but failed.\n\n"
                "TASK:\n" + task + "\n\nPROGRAM:\n" + code
                + "\n\nERROR/PROBLEM:\n" + err
                + "\n\nReply with the corrected complete program in one " + FENCE
                + "python code block and nothing else.",
                temperature=0.0, max_tokens=400,
            )
            code2 = _extract_code(fix)
            try:
                compile(code2, "task.py", "exec")
                ans = run_program(code2, env)
                if ans is not None:
                    return ans
            except (SyntaxError, ValueError):
                pass
        except (SyntaxError, ValueError):
            pass

    # Fallback: ask the small model directly for the final answer only.
    direct = env.small(
        task + "\n\nReply with ONLY the final answer, exactly as the task asks for it "
        "(no explanation, no restating the question, no period at the end).",
        temperature=0.0, max_tokens=400,
    )
    text = direct.strip()
    if not text:
        return text
    # If the model ignored instructions, take the last non-empty line.
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return lines[-1] if lines else text


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "The current version asks a small model to write a Python program per task, runs it with env.python, and falls back to asking the small model directly. Improve on this (e.g. better prompting, output extraction, retries) but stay within the tool limits: at most 3 env.small calls and 6 env.python calls per task.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return _extract_code(env.big(prompt))
