
"""Version 3: solve() writes and runs a Python program to compute the answer,
with retries, a larger knowledge base, much stronger instructions for string
and list manipulation, probability and counting tasks, and family-relation
logic; a direct-answer fallback with strict cleaning. improve() shows the big
model the improvement history and asks it to refine the general method."""

FENCE = "`" * 3

# Facts the small model often gets wrong or does not know.
KNOWLEDGE = (
    "- Legs: cow, sheep, cat, giraffe, tiger, dog, horse, pig, lion, bear, deer, goat = 4; "
    "human, bird, chicken, penguin = 2; spider = 8; insect (ant, bee, fly) = 6; "
    "starfish = 5; crab = 10; snake, fish, worm, snail = 0.\n"
    "- A standard deck has 52 cards, 4 suits, 13 ranks per suit. A standard die has 6 faces.\n"
    "- dozen = 12, pair = 2, score = 20, fortnight = 14 days, year = 365 days (366 in a leap year).\n"
    "- Coin/dice probabilities: use math.comb. E.g. P(exactly k heads in n flips) = math.comb(n,k)/2**n.\n"
    "- Family logic: all siblings of Alice share the same brothers and sisters. If Alice has "
    "B brothers and S sisters, then Alice's brother has B-1 brothers and S sisters (Alice is one of his sisters).\n"
    "- String/list tasks: actually perform the operation in code. s[::-1] reverses a string; "
    "' '.join(words) or ', '.join(words) joins lists; words[::-1] reverses a list."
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
                 "so the answer is", "output:", "solution:"):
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
        "  If the task says 'single word' print just that word; if it asks for a comma-separated list, print just the\n"
        "  list with the exact spacing requested (e.g. a space after each comma); never print a sentence or explanation.\n"
        "- For string manipulation (reverse a word, reverse word order, sort words, count letters), DO the operation\n"
        "  in code on the literal given: e.g. word[::-1], or ' '.join(task_words[::-1]). Do not guess the result.\n"
        "- For probability/counting use exact arithmetic: math.comb, math.factorial, fractions.Fraction.\n"
        "  If the expected answer looks like a decimal, print the decimal (e.g. print(round or the exact float));\n"
        "  if it looks like a fraction, print the reduced fraction.\n"
        "- For logic puzzles, encode the relationships in code or carefully reasoned comments, then print the answer.\n\n"
        "Facts that may help:\n" + KNOWLEDGE + "\n\n"
        "TASK: " + task + "\n\nReply with the program in one " + FENCE + "python code block."
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    code = _extract_block(env.small(_program_prompt(task)))
    if code:
        r = env.python(code)
        out = (r.get("stdout") or "").strip()
        if out:
            return _clean(out)
        # Retry: show the error and ask for a fixed program.
        fix_prompt = (
            "This Python program was meant to answer a task but has a bug.\n\n"
            "TASK: " + task + "\n\nPROGRAM:\n" + FENCE + "python\n" + code + "\n" + FENCE +
            "\n\nERROR:\n" + ((r.get("stderr") or "the program printed nothing")[:400]) +
            "\n\nReply with the fixed program in one " + FENCE + "python code block. "
            "It must still print exactly one line: only the answer, in the exact format the task asks for."
        )
        code2 = _extract_block(env.small(fix_prompt))
        if code2:
            r2 = env.python(code2)
            out2 = (r2.get("stdout") or "").strip()
            if out2:
                return _clean(out2)
    # Fallback: answer directly with the small model, with strict formatting.
    direct = env.small(
        task + "\n\nReply with only the final answer, in the exact format the task asks for "
        "(a single word if it asks for a single word, just the number if it asks for a number, "
        "just the list if it asks for a list, matching the requested comma/spacing format exactly). "
        "No extra words, no sentence. If asked to reverse or rearrange text, do it carefully character by character."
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
        "model gets wrong (family logic, string reversal, probabilities, combinatorics), stricter output-format handling, better use of the\n"
        "limited small-model and python calls, a smarter improve().\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nHISTORY:\n" + hist_txt
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
