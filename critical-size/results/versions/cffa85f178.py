
"""Version 2: solve() has the small model write a short Python program that
computes the answer, runs it with env.python, retries once on failure with the
error, asks the model to choose among candidate lines when the program prints
several, and falls back to asking the model directly. improve() rewrites the
whole file using the big model."""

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
                 "The answer is", "the answer is", "Result:", "Output:"):
        if ans.startswith(pref):
            ans = ans[len(pref):].strip()
    return ans.strip()


def program_prompt(task, retry_err=""):
    base = (
        "Write a complete Python 3 program (standard library only) that computes the "
        "answer to the task below and prints the final answer.\n"
        "Rules:\n"
        "- Do not read input; hard-code the data from the task. Copy every number and "
        "string in the task EXACTLY, character by character.\n"
        "- The program must print the final answer on its last line: no labels, no "
        "explanation. If several candidate answers are genuinely possible (e.g. a "
        "cipher with an unknown shift), print one candidate per line instead of guessing.\n"
        "- Use the exact output format the task requests (e.g. if it asks for a "
        "comma-separated list, print items separated by ', ' with no brackets or quotes).\n"
        "- For probabilities, odds or fractions: use fractions.Fraction, reduce it, and "
        "print it as 'numerator/denominator' (e.g. 331/816). Print 1 or 0 without a "
        "denominator only if the fraction is exactly whole.\n"
        "- If the answer is a float, print it rounded to 10 decimal places; if it is a "
        "whole number, print it as an integer with no decimal point.\n"
        "- Compute the answer with code (math, itertools, re, fractions, string methods, "
        "etc.); do not just print a guessed value.\n"
        "- Simulate or enumerate exhaustively when unsure (e.g. count legs by looking up "
        "each animal, enumerate dice rolls with itertools.product, try all swaps or all "
        "shifts). Prefer brute force over clever formulas.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in one " + FENCE + "python code block."
    )
    if retry_err:
        base += ("\n\nYour previous program failed. Error:\n" + retry_err +
                 "\nWrite a corrected, simpler program that follows the rules exactly.")
    return base


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    last_err = ""
    best = ""
    for attempt in range(2):
        code = get_code(env.small(program_prompt(task, last_err), max_tokens=400))
        if code:
            try:
                r = env.python(code)
            except Exception as e:
                last_err = "env.python failed: " + str(e)[:200]
                continue
            out = (r.get("stdout") or "").strip()
            if out:
                lines = [l for l in out.splitlines() if l.strip()]
                if len(lines) == 1:
                    ans = clean_output(out)
                    if ans:
                        return ans
                elif len(lines) <= 40 and attempt == 0:
                    # Several candidates (e.g. all Caesar shifts): ask which fits.
                    best = lines[-1]
                    try:
                        pick = env.small(
                            "Task:\n" + task +
                            "\n\nA program printed these candidate answers, one per line:\n" +
                            "\n".join(lines) +
                            "\n\nWhich single line is the correct final answer to the task? "
                            "Reply with ONLY that line, copied exactly.",
                            max_tokens=150,
                        )
                        pick = clean_output(pick)
                        if pick and pick in lines:
                            return pick
                    except Exception:
                        pass
                else:
                    ans = clean_output(out)
                    if ans:
                        best = ans
                        return ans
            last_err = ((r.get("stderr") or "empty stdout"))[:300]
        else:
            last_err = "reply contained no runnable Python code"
    # Fallback: ask the small model directly for the answer.
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            max_tokens=150,
        )
        ans = clean_output(direct)
        if ans:
            return ans
    except Exception:
        pass
    return best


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
        "computes the answer, runs it with env.python, retries once on failure, asks the "
        "model to pick among candidate output lines when the program prints several, then "
        "falls back to asking the small model directly. Keep what works; fix what fails.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
