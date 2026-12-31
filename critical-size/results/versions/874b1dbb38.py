
"""Version 2, self-improved. solve() generates a Python program that computes the
answer, with error-feedback repair, then falls back to asking the small model."""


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
    """Pull a python code block out of a small-model reply."""
    if FENCE + "python" in reply:
        part = reply.split(FENCE + "python", 1)[1]
    elif FENCE in reply:
        part = reply.split(FENCE, 1)[1]
    else:
        return None
    return part.split(FENCE, 1)[0]


def _run(code):
    """Run generated code, return the last non-empty stdout line or None."""
    try:
        r = env_run(code)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    if not out:
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else None


def env_run(code):
    import sys
    return _ENV.python(code)


_ENV = None  # set in solve()


TIPS = (
    "General tips for the program:\n"
    "- Print ONLY the final answer on the last line, exactly in the format the task "
    "requests (include prefixes like 0x for hex if the task uses/asks for hex, keep "
    "fractions reduced like 3/7, include units only if the task shows them in the expected answer).\n"
    "- Never hardcode a guessed answer; compute it in code.\n"
    "- Probability / counting / dice / combinatorics: brute-force the whole sample space "
    "with itertools.product (or itertools.combinations) and use fractions.Fraction, "
    "reduced. Enumerate every outcome; do not approximate with decimals.\n"
    "- Bit/hex arithmetic: use Python ints with the exact operators given; mask to the "
    "needed width only if the task says so; print with hex() so the 0x prefix appears "
    "when the task expects hex.\n"
    "- Animal/leg counting word problems: use these leg counts: spider/scorpion/tarantula 8, "
    "any insect (bee, ant, fly, firefly, mantis, beetle, cricket) 6, sheep/cow/pig/horse/dog/"
    "cat/chicken/duck/goat 4, fish/snake/worm 0, shrimp/prawn 10, lobster/crab 10, woodlouse 14, "
    "centipede 100, millipede 1000, snail 1, octopus 8, starfish 5.\n"
    "- String/array puzzles (alternating strings, swaps, sorting steps): implement the "
    "straightforward algorithm explicitly, don't guess. For minimum swaps to alternate a "
    "binary string: try both target patterns ('01'* and '10'*), count mismatched positions "
    "on each side, answer is min of max(mismatches of each kind) when counts allow, else -1.\n"
    "- Logic riddles / constraint puzzles: encode entities and constraints as variables and "
    "search over possibilities with loops rather than reasoning in comments.\n"
)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    _ENV = env  # noqa
    globals()["_ENV"] = env

    code_prompt = (
        "Write a short Python program (standard library only) that solves the task below "
        "and prints ONLY the final answer, nothing else. The program must not read input.\n"
        + TIPS +
        "\nTASK:\n" + task + "\n\n"
        "Reply with one " + FENCE + "python code block containing the complete program."
    )
    code = None
    try:
        reply = env.small(code_prompt, temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    code = _extract_code(reply)
    if code:
        try: compile(code, "task.py", "exec")
        except Exception: code = None
    if code:
        out = _run(code)
        if out is not None:
            return out

    # Attempt 2: repair the program with the error, or generate it again.
    if code:
        try:
            r = env.python(code)
            err = (r.get("stderr") or "")[-300:]
        except Exception:
            err = "the program produced no output"
        try:
            reply = env.small(
                "This Python program was meant to solve the task but failed.\nPROGRAM:\n" + code +
                "\nERROR/PROBLEM:\n" + err +
                "\nTASK:\n" + task + "\n" + TIPS +
                "\nReply with a fixed complete program in one " + FENCE + "python code block.",
                temperature=0.0, max_tokens=400)
        except Exception:
            reply = ""
        code2 = _extract_code(reply)
        if code2:
            try: compile(code2, "task.py", "exec")
            except Exception: code2 = None
        if code2:
            out = _run(code2)
            if out is not None:
                return out
        # Program ran but output looked wrong OR no second program; try direct answer.
        try:
            ans = env.small(
                task + "\n\nThink carefully step by step, then reply with ONLY the final "
                "answer in the exact format requested, nothing else.",
                temperature=0.0, max_tokens=400)
        except Exception:
            ans = ""
        ans = (ans or "").strip()
        if ans:
            return ans

    # Attempt 3: direct answer from the small model (when no program existed).
    if not code:
        try:
            ans = env.small(
                task + "\n\nThink carefully step by step, then reply with ONLY the final "
                "answer in the exact format requested, nothing else.",
                temperature=0.0, max_tokens=400)
            ans = ans.strip()
            if ans:
                return ans
        except Exception:
            pass
        # Last resort: one more program attempt with a simpler prompt.
        try:
            reply = env.small(
                "Solve this task. Reply with a " + FENCE + "python code block whose program "
                "prints the final answer only.\nTASK:\n" + task,
                temperature=0.0, max_tokens=400)
            code3 = _extract_code(reply)
            if code3:
                out = _run(code3)
                if out is not None:
                    return out
        except Exception:
            pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    history = ""
    for h in report.get("history", [])[-3:]:
        history += "\nEARLIER ATTEMPT score " + str(h.get("score")) + " accepted=" + str(h.get("accepted"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Key ideas that work: solve() asks the small model to WRITE A PYTHON PROGRAM that computes the answer and runs it with env.python; "
        "if the program fails, it retries once with the error message; then it falls back to asking the small model directly. "
        "The prompt includes domain tips (leg counts of animals, brute-force enumeration with itertools and fractions.Fraction for "
        "probability, exact output formatting like 0x prefixes). env.small is unreliable at arithmetic and spelling; env.python is exact. "
        "Keep the small-call budget (max 3 per task) and python-run budget (max 6 per task).\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
