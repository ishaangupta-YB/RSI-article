
"""Version 2. solve() now uses a robust code-generation loop with format hints,
fact hints (animal legs, hex formatting), error-feedback retry, and a direct-answer fallback."""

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


def _extract_code(reply):
    """Pull Python code out of a small-model reply."""
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python")[1].split(FENCE)[0].strip()
    if FENCE in reply:
        return reply.split(FENCE)[1].split(FENCE)[0].strip()
    return reply.strip()


HINTS = (
    "Rules for the program:\n"
    "- It must print ONLY the final answer on stdout: no labels, no 'Answer:', no explanation.\n"
    "- Match the exact output format the task demands (e.g. comma-separated lists as 'a, b, c'; "
    "hexadecimal with a 0x prefix like -0x308d; plain integers; lowercase base-10+ digits).\n"
    "- Use correct real-world facts. Leg counts: cat/dog/tiger/lion/deer/horse/cow/sheep/bear/mouse 4; "
    "spider 8; insect/cockroach/grasshopper/bee/ant/beetle/butterfly 6; bird/human/monkey/ape 2; "
    "flatworm/snake/fish/worm/snail/centipede-use-its-legs 0 unless stated.\n"
    "- For bit-twiddling/hex tasks: Python ints are arbitrary precision; compute exactly as written "
    "and format negatives like -0x308d (use a custom formatter if needed).\n"
    "- For word/list tasks, do the manipulation in Python (split on ', ' etc.) rather than by hand.\n"
    "- Keep it simple and deterministic. End with a single print(...) of the answer string.\n"
)


def solve(task, env):
    """Answer one task: generate a Python program, run it, retry on error, else fall back."""
    prompt = (
        "Task: " + task + "\n\n"
        "Write a complete Python 3 program (standard library only) that computes the answer.\n"
        + HINTS +
        "Reply with the code only, inside a ```python block."
    )
    code = _extract_code(env.small(prompt, temperature=0.0))

    try:
        result = env.python(code)
        err = result.get("stderr") or ""
        out = (result.get("stdout") or "").strip()
        # Retry once with the error message if the script crashed or printed nothing.
        if (err or not out) and err != "None":
            fix_prompt = (
                "Task: " + task + "\n\nThis program failed:\n" + code +
                "\nError:\n" + err[:300] +
                "\n\nRewrite it correctly. " + HINTS +
                "Reply with the code only, inside a ```python block."
            )
            code = _extract_code(env.small(fix_prompt, temperature=0.0))
            result = env.python(code)
            err = result.get("stderr") or ""
            out = (result.get("stdout") or "").strip()
        if out and not err:
            return out
    except Exception:
        pass

    # Fallback: answer directly with the small model.
    direct = env.small(
        task + "\n\nReply with only the final answer, exactly in the format the task requests.",
        temperature=0.0,
    ).strip()
    if direct:
        return direct
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method, not just these cases.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nGuidance:\n"
        "- solve() should keep the strategy of having env.small write a Python program and running it "
        "with env.python, but make it more robust: better prompts (exact output format, real-world facts "
        "like animal leg counts), retry with the error message when the script crashes, and fall back to "
        "a direct env.small answer when code fails.\n"
        "- Watch out for output-format mismatches (extra labels, wrong separators, echoing the input).\n"
        "- solve() may make at most 3 env.small calls and 6 env.python calls per task; stay within that.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
