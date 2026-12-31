
"""Version 3: program-execution core with two independent program attempts,
sharper prompts (exact output format, fractions via fractions.Fraction,
expanded animal-leg table, single-word answers, alternating-string hints),
and a direct-answer tiebreaker with majority voting."""

FENCE = "`" * 3

ANIMAL_HINT = (
    "If the task involves counting animal legs, use these counts: spiders and "
    "other arachnids 8; insects of any kind (butterfly, firefly, fly, bee, ant, "
    "beetle, dragonfly, moth, cricket, grasshopper, cicada, ladybug) 6; "
    "mammals (sheep, cow, dog, cat, horse, pig, giraffe, elephant, mouse, "
    "rabbit, fox, lion, tiger, bear, deer, goat, human) 4; birds (chicken, "
    "duck, owl, eagle) 2; humans 2; anything worm-like (worm, flatworm, "
    "ringworm, caterpillar, slug, sea slug), snakes, eels, fish, jellyfish, "
    "snails 0; octopus 8; crabs 10; centipedes are NOT 100 (they have one pair "
    "per segment). Ignore odd spellings/plurals of animal names."
)

FORMAT_HINT = (
    "- Match the requested output format EXACTLY: if the task asks for a "
    "reduced fraction (like 7/20), use fractions.Fraction and print it as "
    "numerator/'/'denominator (print int(frac) only if the denominator is 1); "
    "never print a decimal unless a decimal is requested. If it asks for a "
    "single word, print exactly one word. If it asks 'how many', print just "
    "the integer. If it asks for a relation like 'father-in-law', print just "
    "that word. If it asks for hex/binary, print in that base. No labels, "
    "no explanation, no extra text."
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
    for prefix in ("answer:", "final answer:", "result:", "the answer is",
                   "final answer is"):
        if low.startswith(prefix):
            ans = ans.split(":", 1)[1].strip() if ":" in ans[:len(prefix)] \
                else ans[len(prefix):].strip()
            low = ans.lower()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
    if ans.endswith(".") and " " not in ans:
        ans = ans[:-1]
    return ans


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = (
        "Write a short Python 3 program (standard library only) that computes the "
        "answer to the task below and prints exactly one line: the final answer.\n"
        "Rules:\n"
        "- Read the task very carefully. Pay close attention to quantifiers and "
        "phrases like 'at least' vs 'exactly', 'total', 'each', 'how many more', "
        "and to who is related to whom or who knows whom.\n"
        "- Do all computation in code, never in your head.\n"
        "- No input(); hard-code the data from the task.\n"
        "- If it is a logic/relationship puzzle, encode the facts and constraints "
        "as data structures in the program and derive the answer from them.\n"
        "- " + ANIMAL_HINT + "\n"
        "- For 'minimum swaps to make a binary string alternating': an "
        "alternating string of length n exists only if the counts of 0s and 1s "
        "differ by at most 1 (n odd: the majority bit must start the string). "
        "Count mismatched positions against the feasible pattern and divide by 2; "
        "return -1 if no pattern is feasible.\n"
        "- For probability questions, use fractions.Fraction throughout and "
        "reduce the fraction; count outcomes with itertools.product or loops, "
        "never by hand-waving.\n"
        "- " + FORMAT_HINT + "\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in a " + FENCE + "python code block."
    )

    answers = []
    last_code = None
    for temp in (0.0, 0.7):
        try:
            reply = env.small(prompt, temperature=temp, max_tokens=400)
        except Exception:
            reply = ""
        code = extract_code(reply or "")
        if not code or not code.strip():
            continue
        if last_code is not None and code.strip() == last_code:
            break
        last_code = code.strip()
        try:
            r = env.python(code)
        except Exception:
            continue
        out = (r.get("stdout") or "").strip()
        if not out:
            continue
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        if not lines:
            continue
        ans = clean_answer(lines[-1])
        if ans:
            answers.append(ans)
            if len(answers) == 2 and answers[0] == answers[1]:
                return answers[0]

    # Direct answer: fallback and/or tiebreaker.
    try:
        reply = env.small(
            task + "\n\nThink through this carefully step by step, then reply "
            "with ONLY the final answer on the last line, nothing else.",
            temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    direct = ""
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
        return max(cands, key=lambda c: votes.count(c))
    if answers:
        return answers[0]
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "Key facts about the environment:\n"
        "- env.small is weak at mental arithmetic and spelling but decent at writing "
        "short Python programs; env.python executes code reliably. Prefer computing "
        "answers in code over asking the model to reason.\n"
        "- Answers are compared by exact string match after trimming, so formatting "
        "matters: reduced fractions as a/b, single words, plain integers, etc.\n"
        "- solve() may call env.small at most 3 times (<=400 tokens) and env.python "
        "at most 6 times per task.\n"
        "- Adding domain hints (animal leg counts, common algorithms) to the program "
        "prompt helps, but keep the prompt under ~400 tokens of output demand.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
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
