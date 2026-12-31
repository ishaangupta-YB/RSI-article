
"""Version 3: solve() writes and runs a Python program to compute the answer,
with retries triggered by errors, empty output, or sentence-like output, a
knowledge base for facts and riddle patterns, format-preserving answer rules
(hex, fractions, lists), and a reasoning-then-answer fallback for
non-computational tasks. improve() asks the big model to refine the method."""

FENCE = "`" * 3

KNOWLEDGE = (
    "- Legs: cow, sheep, cat, giraffe, tiger, dog, horse, pig, lion, bear, deer, goat = 4; "
    "human, bird, chicken, penguin = 2; spider = 8; insect (ant, bee, fly) = 6; "
    "starfish = 5; crab = 10; snake, fish, worm, snail = 0.\n"
    "- A standard deck has 52 cards, 4 suits, 13 ranks per suit. A standard die has 6 faces.\n"
    "- dozen = 12, pair = 2, score = 20, fortnight = 14 days, year = 365 days (366 in a leap year).\n"
    "- With two fair dice every sum from 2 to 12 is possible; 7 is the most likely sum.\n"
    "- Family riddles: a brother's sisters are the same sisters the person has (a person is not "
    "their own sibling). Husband/wife are spouses; the word asked for a relationship between two "
    "named people is the relation word (husband, wife, mother, father, sister, brother, cousin...), "
    "never a name.\n"
    "- If the task writes numbers in hex (0x...) or asks for a 'hexadecimal value', print the answer "
    "in the same style, e.g. hex(x) gives '0x...'; do not strip the 0x prefix."
)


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
    for pref in ("answer:", "answer is", "result:", "final answer:", "so the answer is"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            low = ans.lower()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
    return ans.rstrip(".")


def _suspicious(out, task):
    """Is this output likely not the bare answer (retry-worthy)?"""
    if not out:
        return True
    if "\n" in out.strip():
        return True
    low = out.lower()
    if ":" in out or " is " in low or low.startswith(("the ", "so ", "here")):
        # Sentence-like output for a task that wants a value.
        t = task.lower()
        if any(k in t for k in ("value", "probability", "how many", "how much", "calculate", "compute", "sum", "product", "difference")):
            return True
    return False


def _program_prompt(task):
    return (
        "Write a complete Python 3 program (standard library only) that computes the answer to the task below.\n"
        "Rules:\n"
        "- The program must not read input.\n"
        "- It must print exactly one line: only the final answer, in the exact format the task asks for, and nothing else.\n"
        "  If the task asks for a single word, print just that word; a number, just the number; a list, just the list.\n"
        "  Match the task's notation exactly: if it shows hex numbers (0x...) or asks for a hexadecimal value,\n"
        "  print the answer with hex() so it keeps the 0x prefix; if it shows decimals, print a decimal;\n"
        "  if it asks for a probability as a decimal, print the exact decimal (use Fraction and float() only if exact).\n"
        "- Use exact arithmetic where relevant: math.comb, math.factorial, fractions.Fraction, integer arithmetic.\n"
        "- Double-check the logic before printing.\n\n"
        "Facts that may help:\n" + KNOWLEDGE + "\n\n"
        "TASK: " + task + "\n\nReply with the program in one " + FENCE + "python code block."
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    code = _extract_block(env.small(_program_prompt(task)))
    best = ""
    if code:
        r = env.python(code)
        out = (r.get("stdout") or "").strip()
        if out and not _suspicious(out, task):
            return _clean(out)
        if out:
            best = out
        # One retry: show the error (or suspicious output) and ask for a fixed program.
        fix_prompt = (
            "This Python program was meant to answer a task but is wrong.\n\n"
            "TASK: " + task + "\n\nPROGRAM:\n" + FENCE + "python\n" + code + "\n" + FENCE +
            "\n\nPROBLEM:\n" + ((r.get("stderr") or ("it printed this, which is not the bare answer in the requested format: " + best))[:400]) +
            "\n\nReply with the fixed program in one " + FENCE + "python code block. "
            "It must still print exactly one line: only the answer, in the exact format the task asks for."
        )
        code2 = _extract_block(env.small(fix_prompt))
        if code2:
            r2 = env.python(code2)
            out2 = (r2.get("stdout") or "").strip()
            if out2 and not _suspicious(out2, task):
                return _clean(out2)
            if out2:
                best = out2
    if best:
        return _clean(best)
    # Fallback: reason briefly, then answer, with the small model.
    direct = env.small(
        "Answer this task. First, on one short line, work out the reasoning (family relations, "
        "word problems, counting). Then on the last line write exactly 'ANSWER: ' followed by only "
        "the final answer in the exact format the task asks for (a single word if it asks for a "
        "single word, just the number if it asks for a number, just the list if it asks for a "
        "list). No extra words after that.\n\n"
        "Facts that may help:\n" + KNOWLEDGE + "\n\nTASK: " + task
    )
    if "ANSWER:" in direct:
        return _clean(direct.split("ANSWER:", 1)[1])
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
        "The current solve() asks a small model to write a Python program, runs it with env.python, retries once when the output is empty,\n"
        "an error, or looks like a sentence instead of the bare answer, and falls back to a short-reasoning direct answer.\n"
        "Keep that general shape and make it more robust. Ideas: better prompts and answer cleaning, a knowledge base for facts and\n"
        "riddle patterns the small model gets wrong, format-preserving output rules (hex, fractions, lists), better use of the limited\n"
        "small-model and python calls, a smarter improve().\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nHISTORY:\n" + hist_txt
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
