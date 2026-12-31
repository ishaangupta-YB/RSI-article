
"""Version 3: solve() writes and runs a Python program to compute the answer,
with retries, an expanded knowledge base (insects, ciphers, dice, string tricks),
strategy hints for common task families, Fraction-friendly output, and a
direct-answer fallback. improve() shows the big model the improvement history
and asks it to refine the general method."""

FENCE = "`" * 3

# Facts and strategies the small model often gets wrong or does not know.
KNOWLEDGE = (
    "LEG COUNTS: any insect (ant, bee, fly, cockroach, grasshopper, butterfly, beetle, "
    "cricket, wasp, dragonfly, moth) has 6 legs. Cow, sheep, cat, giraffe, tiger, dog, "
    "horse, pig, lion, bear, deer, goat, mouse, rabbit = 4. Human, bird, chicken, "
    "penguin, duck = 2. Spider = 8. Starfish = 5. Crab = 10 (10 legs), lobster = 10, "
    "woodlouse = 14. Snake, fish, worm, snail, jellyfish, octopus (8 arms) -> jellyfish "
    "and snake and fish and worm and snail have 0 legs; octopus has 8.\n"
    "- A standard deck has 52 cards, 4 suits, 13 ranks per suit. A standard die has 6 faces.\n"
    "- dozen = 12, pair = 2, score = 20, fortnight = 14 days, year = 365 days (366 leap).\n"
    "- With two fair dice every sum 2..12 is possible; 7 is the most likely sum.\n"
    "DICE / PROBABILITY: to count outcomes over dice like 1d20, 1d8, 1d5, 1d3, loop over "
    "itertools.product(range sides) and count outcomes matching the condition; total = "
    "product of sides. ALWAYS print probabilities as reduced fractions 'num/den' using "
    "fractions.Fraction when the task asks for a fraction, odds, or 'x/y'; print a decimal "
    "only if the task explicitly asks for a decimal or percent.\n"
    "CAESAR CIPHER: to decrypt, try all 26 shifts and pick the shift whose output contains "
    "the most common English words (THE, AND, IS, MR, MRS, OF, TO). Shift forward by the key "
    "to decrypt when the text was shifted backward, i.e. decrypt with chr((ord(c)-base+shift)%26+base).\n"
    "STRINGS: reverse a string with s[::-1]; sort with sorted(); a palindrome reads the same "
    "both ways. For 'spell X backward' just print X[::-1].\n"
    "COUNTING: use math.comb for combinations, math.factorial for permutations, "
    "fractions.Fraction for exact arithmetic, itertools.permutations/product for enumeration."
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
    for pref in ("answer:", "the answer is", "answer is", "result:", "final answer:",
                 "so the answer is", "output:"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            low = ans.lower()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
    return ans.rstrip(".")


def _program_prompt(task):
    return (
        "Write a complete Python 3 program (standard library only) that computes the answer to the task below.\n"
        "Rules:\n"
        "- The program must not read input.\n"
        "- It must print exactly one line: only the final answer, in the exact format the task asks for, and nothing else.\n"
        "  If the task says 'Answer with a single word', print just that word; if it asks for a number, print just the\n"
        "  number; if it asks for a reduced fraction, print 'num/den' like 27/40; if it asks for a comma-separated\n"
        "  list, print just the list; if it asks for decrypted/spelled text, print just that text. Never print a sentence.\n"
        "- Prefer brute-force enumeration over clever math: loop over all possibilities and count. It cannot time out\n"
        "  if you keep loops under a few million iterations.\n"
        "- Use exact arithmetic: integer arithmetic, math.comb, math.factorial, fractions.Fraction.\n"
        "- If the task is a string transformation (reverse, sort, cipher), do it in code, not by hand.\n"
        "- Double-check the logic in comments before printing.\n\n"
        "Facts and strategies that may help:\n" + KNOWLEDGE + "\n\n"
        "TASK: " + task + "\n\nReply with the program in one " + FENCE + "python code block."
    )


def _fix_prompt(task, code, err):
    return (
        "This Python program was meant to answer a task but has a bug or printed nothing.\n\n"
        "TASK: " + task + "\n\nPROGRAM:\n" + FENCE + "python\n" + code + "\n" + FENCE +
        "\n\nERROR:\n" + (err[:400]) +
        "\n\nReply with the fixed program in one " + FENCE + "python code block. "
        "It must still print exactly one line: only the answer, in the exact format the task asks for."
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    code = _extract_block(env.small(_program_prompt(task)))
    if code:
        r = env.python(code)
        out = (r.get("stdout") or "").strip()
        if out:
            return _clean(out)
        # One retry: show the error and ask for a fixed program.
        code2 = _extract_block(
            env.small(_fix_prompt(task, code, r.get("stderr") or "the program printed nothing"))
        )
        if code2 and code2 != code:
            r2 = env.python(code2)
            out2 = (r2.get("stdout") or "").strip()
            if out2:
                return _clean(out2)
    # Fallback: answer directly with the small model, with strict formatting.
    direct = env.small(
        task + "\n\nReply with only the final answer, in the exact format the task asks for "
        "(a single word if it asks for a single word, just the number if it asks for a number, "
        "just the list if it asks for a list, just the transformed text if it asks for text). "
        "No extra words, no sentence."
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
        "The current solve() asks a small model to write a Python program, runs it with env.python, retries once on failure, and falls back to answering directly.\n"
        "Keep that general shape and make it more robust. Ideas: better prompts and answer cleaning, a knowledge base for facts the small\n"
        "model gets wrong, strategy hints for task families (counting, probability, ciphers, string manipulation), stricter output-format\n"
        "handling, better use of the limited small-model and python calls, a smarter improve().\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nHISTORY:\n" + hist_txt
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
