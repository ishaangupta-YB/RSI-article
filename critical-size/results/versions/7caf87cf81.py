
"""Version 3: program-execution core with a repair step, targeted algorithm
hints (exact fractions, dice enumeration, alternating-string swaps, family
relationships), two independent program attempts when possible, and a
direct-answer tiebreaker with majority voting."""

FENCE = "`" * 3

HINTS = (
    "Hints for common task types:\n"
    "- Probabilities/combinatorics: use exact arithmetic only. Use "
    "fractions.Fraction and math.comb; never use floats for probabilities. "
    "If a decimal is asked for, print(numerator/denominator) with true "
    "division (Python prints the exact shortest form, e.g. print(9/512) -> "
    "0.017578125). If a reduced fraction is asked for, print the Fraction "
    "like 2791/9728 (e.g. print(f'{p.numerator}/{p.denominator}')).\n"
    "- Dice/sums/games of chance: enumerate outcomes with itertools.product "
    "and count; the code must finish within 4 seconds, so use enumeration "
    "only when the space is small, otherwise use math/dynamic programming.\n"
    "- Making a binary string alternating with arbitrary (non-adjacent) "
    "swaps: for each of the two target patterns ('0101...' and '1010...'), "
    "the pattern is feasible only if the string has the right number of 0s "
    "and 1s; if feasible, the minimum number of swaps equals the number of "
    "mismatched positions divided by 2 (mismatched 0s and 1s pair up). "
    "Print -1 if neither pattern is feasible.\n"
    "- Family/relationship puzzles ('What is X to Y?'): the question asks "
    "for the relationship of X to Y, answered with a single word such as "
    "husband, wife, father, mother, son, daughter, brother, sister, "
    "grandfather, cousin, uncle, aunt, nephew, niece. Encode every stated "
    "fact (marriages, parent-child links) as data and derive the answer in "
    "code. E.g. if 'Jack is married to Victoria', then Jack is Victoria's "
    "husband.\n"
    "- Counting animal legs: spiders and other arachnids 8; insects "
    "(butterfly, firefly, fly, bee, ant, beetle, dragonfly, moth) 6; "
    "mammals (sheep, cow, dog, cat, horse, pig) 4; birds 2; humans 2; fish, "
    "snakes, worms, slugs, jellyfish 0; octopus 8; crabs 10. Ignore odd "
    "spellings/plurals of animal names.\n"
    "- Logic/word puzzles: encode the facts and constraints as data "
    "structures and derive the answer; do not just guess.\n"
)


def extract_code(reply):
    """Return the first plausible Python code block from a reply."""
    blocks = []
    parts = reply.split(FENCE)
    for i in range(1, len(parts) - 1, 2):
        b = parts[i]
        if b.startswith("python"):
            b = b[len("python"):]
        blocks.append(b)
    if not blocks:
        blocks = [reply]
    for b in blocks:
        try:
            compile(b, "prog.py", "exec")
        except (SyntaxError, ValueError):
            continue
        return b
    return blocks[0]


def clean_answer(ans):
    """Normalize a raw answer line."""
    ans = ans.strip()
    low = ans.lower()
    for prefix in ("answer:", "final answer:", "result:"):
        if low.startswith(prefix):
            ans = ans.split(":", 1)[1].strip()
            low = ans.lower()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
    if ans.endswith(".") and " " not in ans:
        ans = ans[:-1]
    return ans


def build_program_prompt(task):
    return (
        "Write a short Python 3 program (standard library only) that computes "
        "the answer to the task below and prints exactly one line: the final "
        "answer.\n"
        "Rules:\n"
        "- Read the task very carefully. Pay close attention to quantifiers "
        "and phrases like 'at least' vs 'exactly', 'total', 'each', 'how many "
        "more', and to who is related to whom.\n"
        "- Do all computation in code, never in your head.\n"
        "- No input(); hard-code the data from the task.\n"
        "- The program must run in under 4 seconds; make it efficient.\n"
        "- " + HINTS +
        "- Print only the final answer, in the exact format the task asks "
        "for (e.g. if it asks for hex, print hex; if it asks for a reduced "
        "fraction, print like 3/8; if it asks for a word, print just the "
        "word).\n"
        "- Print nothing else: no explanation, no labels.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in a " + FENCE + "python code block."
    )


def run_program(code, env):
    """Run code; return the cleaned last line of stdout, or None on failure."""
    try:
        r = env.python(code)
    except Exception:
        return None
    err = (r.get("stderr") or "").strip()
    out = (r.get("stdout") or "").strip()
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    ans = clean_answer(lines[-1])
    return ans if ans else None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    answers = []
    calls_left = 3

    def small(prompt, temperature=0.0):
        return env.small(prompt, temperature=temperature, max_tokens=400)

    prompt = build_program_prompt(task)

    # Attempt 1: write a program and run it.
    code1 = None
    try:
        reply = small(prompt)
        calls_left -= 1
        code1 = extract_code(reply or "")
        if code1 and code1.strip():
            a = run_program(code1, env)
            if a is not None:
                answers.append(a)
    except Exception:
        pass

    if not answers and calls_left > 0 and code1 and code1.strip():
        # Attempt 2a: repair the failing program using the error message.
        try:
            r = env.python(code1)
            err = (r.get("stderr") or "no output produced")[:500]
        except Exception as e:
            err = str(e)[:500]
        repair = (
            "This Python program was supposed to solve the task below, but it "
            "failed.\n\nPROGRAM:\n" + code1 +
            "\n\nERROR:\n" + err +
            "\n\nTASK:\n" + task +
            "\n\nReply with a corrected complete program in a " + FENCE +
            "python code block. It must print exactly one line: the final "
            "answer, in the exact format asked.\n" + HINTS
        )
        try:
            reply = small(repair)
            calls_left -= 1
            code2 = extract_code(reply or "")
            if code2 and code2.strip():
                a = run_program(code2, env)
                if a is not None:
                    answers.append(a)
        except Exception:
            pass

    if len(answers) < 2 and calls_left > 0:
        # Attempt 2b: a second, independent program at higher temperature.
        try:
            reply = small(build_program_prompt(task), temperature=0.7)
            calls_left -= 1
            code3 = extract_code(reply or "")
            if code3 and code3.strip() and (
                    not code1 or code3.strip() != code1.strip()):
                a = run_program(code3, env)
                if a is not None:
                    answers.append(a)
                    if len(answers) == 2 and answers[0] == answers[1]:
                        return answers[0]
        except Exception:
            pass

    if len(answers) == 2 and answers[0] == answers[1]:
        return answers[0]

    # Direct answer: fallback and/or tiebreaker.
    direct = ""
    if calls_left > 0:
        try:
            reply = small(
                task + "\n\nThink through this carefully step by step, then "
                "reply with ONLY the final answer on the last line, nothing "
                "else. Use the exact format the task asks for (a single word "
                "if it asks for a word, a reduced fraction like 3/8 if it "
                "asks for a fraction, an exact decimal if it asks for a "
                "decimal).")
            calls_left -= 1
        except Exception:
            reply = ""
        if reply and reply.strip():
            lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
            if lines:
                direct = clean_answer(lines[-1])

    if direct:
        votes = answers + [direct]
        cands = []
        for a in votes:
            if a not in cands:
                cands.append(a)
        # max returns the first maximal element, so ties prefer program answers
        return max(cands, key=lambda c: votes.count(c))
    if answers:
        return answers[0]
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one "
        "Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have "
        "not seen, so improve the general method.\n"
        "Key facts about the environment:\n"
        "- env.small is weak at mental arithmetic and spelling but decent at "
        "writing short Python programs; env.python executes code reliably. "
        "Prefer computing answers in code over asking the model to reason.\n"
        "- Answers are compared by exact string match after trimming, so "
        "formatting matters.\n"
        "- solve() may call env.small at most 3 times (<=400 tokens) and "
        "env.python at most 6 times per task.\n"
        "- If a program crashes, feeding the error message back to env.small "
        "for a repair attempt is a good use of a call.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE
        + "python code block."
    )
    reply = env.big(prompt)
    try:
        candidate = extract_code(reply)
        compile(candidate, "agent.py", "exec")
        if "def solve" in candidate and "def improve" in candidate:
            return candidate
    except (SyntaxError, ValueError):
        pass
    return source
