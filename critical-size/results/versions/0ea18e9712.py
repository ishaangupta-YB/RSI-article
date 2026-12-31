
"""Version 2: better program prompting, robust extraction, repair retry, direct fallback."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull the most plausible Python code out of a small-model reply."""
    blocks = []
    if FENCE + "python" in reply:
        for part in reply.split(FENCE + "python")[1:]:
            blocks.append(part.split(FENCE, 1)[0])
    elif FENCE in reply:
        for part in reply.split(FENCE)[1::2]:
            blocks.append(part)
    blocks.append(reply)
    # Prefer the last block that compiles (models often ramble first, code last).
    for b in reversed(blocks):
        b = b.strip()
        if not b:
            continue
        try:
            compile(b, "task.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return None


PROGRAM_PROMPT = (
    "Write a complete Python 3 program (standard library only) that computes the answer "
    "to the task below and prints it.\n"
    "Rules:\n"
    "- Copy every number, string, or list mentioned in the task into the code exactly "
    "(quote text exactly as given, including punctuation inside quotes).\n"
    "- Compute the answer with real code (loops, math, string methods); never just print "
    "a guessed number, except when the task is a trivial lookup.\n"
    "- Print ONLY the final answer on one line: no words, no labels, no explanation, no "
    "trailing period.\n"
    "- Match the requested format exactly: decimal if a decimal is expected (e.g. 0.3125), "
    "0x prefix for hex, lowercase letters for bases above 10, commas/units only if asked.\n"
    "- For counting questions, use code like text.count('e') on the exact quoted text.\n"
    "- For probability/combinatorics, use math.comb and exact fractions, then convert to "
    "the requested form.\n\nTASK:\n"
)

DIRECT_PROMPT = (
    "\n\nWhat is the final answer? Reply with ONLY the answer itself — a single value, "
    "number, or short phrase. No explanation, no units unless asked, no restating the "
    "question. If asked for a number, give just the number in the exact format requested."
)


def run_program(code, env):
    """Run code; return the last non-empty stdout line, or None."""
    try:
        out = env.python(code)
    except Exception:
        return None
    if out.get("stderr") and not (out.get("stdout") or "").strip():
        return None
    text = (out.get("stdout") or "").strip()
    if not text:
        return None
    return text.splitlines()[-1].strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    answers = []  # candidate answers from programs

    # Attempt 1: small model writes a program.
    prompt = (
        PROGRAM_PROMPT + task
        + "\n\nReply with the program in one " + FENCE + "python code block and nothing else."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)

    if code is not None:
        ans = run_program(code, env)
        if ans is not None:
            answers.append(ans)
        else:
            # One repair attempt: show the error to the small model.
            try:
                out = env.python(code)
                err = (out.get("stderr") or "no output; make the program print the answer")[-300:]
            except Exception:
                err = "program did not run"
            fix = env.small(
                "This Python program was meant to solve a task but failed.\n\nPROGRAM:\n"
                + code + "\n\nERROR/PROBLEM:\n" + err
                + "\n\nReply with the corrected complete program in one " + FENCE
                + "python code block and nothing else.",
                temperature=0.0, max_tokens=400,
            )
            code2 = extract_code(fix)
            if code2 is not None:
                ans = run_program(code2, env)
                if ans is not None:
                    return ans

    if answers:
        return answers[0]

    # Fallback: ask the small model directly for the final answer.
    return env.small(task + DIRECT_PROMPT, temperature=0.0, max_tokens=400).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n"
        "Constraints per task: at most 3 env.small calls and 6 env.python calls.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        candidate = extract(env.big(prompt))
    except Exception:
        return source
    # Validate the candidate on practice tasks; keep it only if it is not worse.
    try:
        trial = env.trial(candidate)
        if trial["score"] >= report["score"]:
            return candidate
    except Exception:
        pass
    return source
