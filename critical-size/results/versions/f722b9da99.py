
"""Version 2: solve() asks the small model for a program, runs it, then asks the
small model to verify the candidate answer. If verification disagrees, one more
corrected-program attempt is made. Rich strategy hints target common failure
modes (ciphers, fractions, base conversion, counting)."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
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


def get_code(reply):
    """Extract a runnable Python program from a model reply, or None."""
    for marker in (FENCE + "python", FENCE):
        if marker in reply:
            for seg in reply.split(marker)[1:]:
                block = seg.split(FENCE, 1)[0]
                try:
                    compile(block, "prog.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def clean_output(text):
    """Reduce program stdout to the most likely final answer string."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    for pref in ("Answer:", "answer:", "ANSWER:", "Final answer:", "final answer:",
                 "The answer is", "the answer is", "Result:", "Output:",
                 "The correct answer is", "Correct answer:"):
        if ans.startswith(pref):
            ans = ans[len(pref):].strip()
    if ans.startswith('"') and ans.endswith('"') and len(ans) > 1:
        ans = ans[1:-1].strip()
    if ans.endswith(".") and not ans.endswith("..") and " " in ans:
        ans = ans[:-1].rstrip()
    return ans.strip()


PROGRAM_PROMPT = (
    "Write a complete Python 3 program (standard library only) that computes the "
    "answer to the task below and prints the final answer.\n"
    "Rules:\n"
    "- Do not read input; hard-code the data from the task.\n"
    "- The program must print ONLY the final answer on its last line: no labels, "
    "no explanation, no extra text.\n"
    "- Use the exact output format the task requests (e.g. a reduced fraction like "
    "5/12, a comma-separated list, plain integer, etc.).\n"
    "- Compute the answer with code; do not just print a guessed value.\n"
    "Strategy hints (apply the relevant ones):\n"
    "- Probabilities/odds: use fractions.Fraction and print it reduced as "
    "numerator/denominator (e.g. Fraction(3,8) -> '3/8'); enumerate the full "
    "outcome space with itertools.product.\n"
    "- Caesar / substitution ciphers: decode by trying every shift (a Caesar shift "
    "of the ciphertext usually means SUBTRACTING the key letter-wise) and print the "
    "decoding that reads as sensible English words. Preserve original spacing and "
    "punctuation, keep letters uppercase if the ciphertext is uppercase.\n"
    "- Base conversion: parse with int(digits, source_base), then convert to the "
    "target base using lowercase letters a-z for digits above 9.\n"
    "- Counting problems (legs, items, totals): define the per-item amount "
    "explicitly in a dict, check each item against the task text, then sum.\n"
    "- String/array puzzles: prefer simple brute force or the direct well-known "
    "algorithm; double-check the exact condition the task asks for (e.g. minimum "
    "swaps = count of mismatched positions // 2 when counts allow).\n"
    "- Re-read the task and make sure you output exactly what was asked, in the "
    "exact format asked.\n\n"
    "TASK:\n" + task + "\n\n"
    "Reply with the program in one " + FENCE + "python code block."
)


def run_program(code, env):
    """Run a program, return cleaned answer or None, plus error info."""
    try:
        r = env.python(code)
    except Exception as e:
        return None, "env.python failed: " + str(e)[:200]
    out = (r.get("stdout") or "").strip()
    if out:
        ans = clean_output(out)
        if ans:
            return ans, ""
    return None, ((r.get("stderr") or "empty stdout"))[:300]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Step 1: get a program and run it.
    code = get_code(env.small(PROGRAM_PROMPT, max_tokens=400))
    answer = None
    if code:
        answer, err = run_program(code, env)
        if answer is None:
            # Retry once with the error message.
            prompt = PROGRAM_PROMPT + "\n\nYour previous program failed. Error:\n" + \
                err + "\nWrite a corrected, simpler program."
            code2 = get_code(env.small(prompt, max_tokens=400))
            if code2:
                answer, _ = run_program(code2, env)
    if answer is None:
        # No runnable program at all: ask directly.
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            max_tokens=150,
        )
        return clean_output(direct)

    # Step 2: verify the candidate answer with the remaining budget.
    verify = env.small(
        "You are checking an answer for correctness.\n\nTASK:\n" + task +
        "\n\nA Python program (which may contain bugs) produced this candidate "
        "answer: " + answer + "\n\nReason carefully about the task and check "
        "whether the candidate answer is correct. If it is correct, reply with "
        "exactly the candidate answer and nothing else. If it is wrong, reply with "
        "the correct answer only, in the exact format the task requests, and "
        "nothing else.",
        max_tokens=200,
    )
    checked = clean_output(verify)
    if not checked or checked == answer:
        return answer

    # Step 3: they disagree; write one more program that settles it.
    prompt = (PROGRAM_PROMPT + "\n\nTwo candidate answers were proposed: '"
              + answer + "' and '" + checked + "'. At least one is wrong. "
              "Compute the answer very carefully and print the correct one.")
    code3 = get_code(env.small(prompt, max_tokens=400))
    if code3:
        ans3, _ = run_program(code3, env)
        if ans3 is not None:
            return ans3
    return checked


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    history = ""
    for h in report.get("history", [])[-3:]:
        history += "\n- attempt score " + str(h.get("score")) + " accepted=" + str(h.get("accepted"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method, not just the listed cases.\n"
        "Current strategy: solve() asks the small model to write a Python program that "
        "computes the answer, runs it with env.python, retries on runtime failure, then "
        "verifies the candidate answer with a second small-model call and, if they "
        "disagree, settles it with one more program. Keep what works; fix what fails.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
