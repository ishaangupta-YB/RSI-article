
"""Version 3: solve() writes and runs a Python program to compute the answer,
with retries, a bug detector for placeholder/variable-name outputs, a larger
knowledge base (family relations, dice enumeration, word/list operations), and
a direct-answer fallback. improve() shows the big model the improvement
history and asks it to refine the general method."""

import re

FENCE = "`" * 3

# Facts the small model often gets wrong or does not know.
KNOWLEDGE = (
    "- Legs: cow, sheep, cat, giraffe, tiger, dog, horse, pig, lion, bear, deer, goat = 4; "
    "human, bird, chicken, penguin = 2; spider = 8; insect (ant, bee, fly) = 6; "
    "starfish = 5; woodlouse = 14; crab = 10; snake, fish, worm, snail = 0.\n"
    "- A standard deck has 52 cards, 4 suits, 13 ranks per suit. A standard die has 6 faces.\n"
    "- dozen = 12, pair = 2, score = 20, fortnight = 14 days, year = 365 days (366 in a leap year).\n"
    "- With two fair dice every sum from 2 to 12 is possible; 7 is the most likely sum.\n"
    "- Family relations: if A is married to B and they have child C, then A and B are C's father/mother\n"
    "  (the parent), and C is their son/daughter. A's spouse's child is A's child. Grandparent/grandchild\n"
    "  skip a generation. Siblings share parents. In-law relations come through marriage.\n"
    "- For dice/probability questions, do not guess formulas: enumerate every outcome with\n"
    "  itertools.product(range(1, n+1), ...) and count, then build the fraction with fractions.Fraction\n"
    "  and print the reduced fraction as numerator/denominator.\n"
    "- For word/list manipulation (reverse, sort, count, rearrange), perform the operation with real\n"
    "  Python list/string operations on the actual items - never just restate the input."
)


def _extract_block(reply, tag="python"):
    """Pull the first code block out of a reply (or the whole reply)."""
    if FENCE + tag in reply:
        reply = reply.split(FENCE + tag, 1)[1]
    if FENCE in reply:
        reply = reply.split(FENCE, 1)[0]
    return reply.strip()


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


def _clean(out):
    """Take the last non-empty line, drop common prefixes, quotes and a trailing period."""
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    low = ans.lower()
    for pref in ("answer:", "the answer is", "answer is", "result:", "final answer:", "so the answer is"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            low = ans.lower()
    # Strip wrapping quotes if the model echoed a string literal.
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
    return ans.rstrip(".")


def _suspicious(out, code):
    """True if the output looks like a variable/placeholder name rather than an answer,
    e.g. the program printed `purple_tiles` instead of its value."""
    if not re.fullmatch(r"[A-Za-z_]\w*", out):
        return False
    # A bare identifier that is assigned somewhere in the code and printed unquoted.
    if re.search(r"^\s*" + re.escape(out) + r"\s*=", code, re.M):
        return True
    if re.search(r"print\(\s*" + re.escape(out) + r"\s*\)", code):
        return True
    return False


def _program_prompt(task):
    return (
        "Write a complete Python 3 program (standard library only) that computes the answer to the task below.\n"
        "Rules:\n"
        "- The program must not read input.\n"
        "- It must print exactly one line: only the final answer, in the exact format the task asks for, and nothing else.\n"
        "  For example: if the task says 'Answer with a single word', print just that word; if it asks for a\n"
        "  comma-separated list, print just the list (match its spacing rules exactly); never print a sentence.\n"
        "- The printed line must be the COMPUTED RESULT itself, never a variable name, placeholder, or a\n"
        "  restatement of the question. If the task asks to reverse a list of words, actually reverse it and\n"
        "  print the reversed items. If it asks for an unknown quantity, solve for it and print the number.\n"
        "- Work out the logic in comments first, then print the answer. Double-check the reasoning.\n"
        "- Use exact arithmetic where relevant: math.comb, math.factorial, fractions.Fraction, integer arithmetic.\n"
        "- For probabilities asked as reduced fractions, use fractions.Fraction and print like 3/7.\n"
        "- For counting/probability over dice, cards, or small combinatorics, brute-force with\n"
        "  itertools.product / itertools.combinations and count - do not trust memorized formulas.\n"
        "- If the task is not a calculation, the program can simply print the answer as a string literal,\n"
        "  but the string must be exactly the answer in the requested format.\n\n"
        "Facts that may help:\n" + KNOWLEDGE + "\n\n"
        "TASK: " + task + "\n\nReply with the program in one " + FENCE + "python code block."
    )


def _run(code, env):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    return out, (r.get("stderr") or "")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    code = _extract_block(env.small(_program_prompt(task)))
    if code:
        out, err = _run(code, env)
        if out and not _suspicious(_clean(out), code):
            return _clean(out)
        # One retry: show the error (or the suspicious output) and ask for a fixed program.
        problem = err[:400] if err else (
            "the program printed '" + _clean(out) + "', which looks like a variable name or "
            "placeholder instead of the actual computed answer"
        )
        fix_prompt = (
            "This Python program was meant to answer a task but is wrong.\n\n"
            "TASK: " + task + "\n\nPROGRAM:\n" + FENCE + "python\n" + code + "\n" + FENCE +
            "\n\nPROBLEM:\n" + problem +
            "\n\nReply with the fixed program in one " + FENCE + "python code block. "
            "It must still print exactly one line: only the answer, in the exact format the task asks for. "
            "Print the computed value itself, never a variable name."
        )
        code2 = _extract_block(env.small(fix_prompt))
        if code2:
            out2, _ = _run(code2, env)
            if out2 and not _suspicious(_clean(out2), code2):
                return _clean(out2)
            if out2:
                return _clean(out2)
    # Fallback: answer directly with the small model, with strict formatting.
    direct = env.small(
        task + "\n\nReply with only the final answer, in the exact format the task asks for "
        "(a single word if it asks for a single word, just the number if it asks for a number, "
        "just the list if it asks for a list). No extra words, no sentence. "
        "If it is a word/list manipulation, actually perform the manipulation."
    )
    return _clean(direct)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    history = report.get("history") or []
    hist_txt = "\n".join(
        "- score " + str(h.get("score", "?")) + (": accepted" if h.get("accepted") else ": rejected")
        for h in history[-5:]
    ) or "(none yet)"
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method, not just these cases.\n"
        "The current solve() asks a small model to write a Python program, runs it with env.python, retries once on failure\n"
        "(including a check for outputs that look like variable names instead of answers), and falls back to answering directly.\n"
        "Keep that general shape and make it more robust. Ideas: better prompts and answer cleaning, a knowledge base for facts the small\n"
        "model gets wrong (family relations, dice enumeration, list/word operations), stricter output-format handling, better use of the\n"
        "limited small-model and python calls, a smarter improve().\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nHISTORY:\n" + hist_txt
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
