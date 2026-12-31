
"""Version 3: program-execution core with task-type-specific strategy hints
(exact fraction arithmetic, brute-force optimization, ratio part-math),
careful-reading prompts, two independent program attempts, direct-answer
tiebreaker with majority voting. improve() now validates candidates with
env.trial and only accepts versions that score at least as well."""

FENCE = "`" * 3

STRATEGY_HINTS = (
    "Strategy hints for common task types (apply whichever fit):\n"
    "- Probability / counting: use exact arithmetic with integers and "
    "fractions.Fraction (e.g. math.comb for coin-flip counts, product of "
    "possible outcomes for dice). Never use floating point for probabilities "
    "unless the task explicitly asks for a decimal. If the task asks for a "
    "reduced fraction like 'a/b', print exactly that using Fraction and "
    "repr(), e.g. print(f'{p.numerator}/{p.denominator}'). If it asks for a "
    "decimal probability, print the exact Fraction as a float only if it is "
    "exact, otherwise print the fraction.\n"
    "- Optimization / 'minimum number of X' tasks (swaps, moves, changes): "
    "brute-force or directly count. E.g. for making a binary string "
    "alternating, try BOTH target patterns ('01' repeating and '10' "
    "repeating), count mismatched positions for each, and the answer is "
    "min over feasible patterns; if neither pattern has a feasible count of "
    "each character, print -1. Remember a swap fixes two positions at once, "
    "so with m mismatches against a target the swap count is m//2 when "
    "counts of 0s and 1s allow that pattern.\n"
    "- Ratio problems: if a:b is the ratio and the total T is given, the "
    "answer for part a is T * a / (a + b). Compute this in code with "
    "integers/fractions; print an integer if it divides exactly.\n"
    "- Logic / relationship puzzles: encode the facts and constraints as "
    "data structures and derive the answer by search over possibilities.\n"
    "- Animal legs / counting facts: spiders and other arachnids 8; insects "
    "(butterfly, bee, ant, fly, beetle, moth) 6; mammals (sheep, cow, dog, "
    "cat, horse, pig) 4; birds and humans 2; fish, snakes, worms, "
    "jellyfish 0; octopus 8; crabs 10. Ignore odd spellings/plurals."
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
    for prefix in ("answer:", "final answer:", "result:", "the answer is"):
        if low.startswith(prefix):
            ans = ans.split(":", 1)[1].strip() if ":" in ans else ans
            low = ans.lower()
    if low.startswith("the answer is"):
        ans = ans[len("the answer is"):].strip()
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
        "'minimum', 'impossible', and to who is related to whom or who knows whom.\n"
        "- Do ALL computation in code, never in your head. Hard-code the data "
        "from the task as literals; never call input().\n"
        "- Use exact integer/fraction arithmetic wherever the answer is a number; "
        "avoid float rounding.\n"
        "- Print only the final answer, in the exact format the task asks for "
        "(hex if it asks for hex, a reduced fraction like 3637/4760 if it asks "
        "for one, a plain integer with no units if it asks for a number).\n"
        "- Print nothing else: no explanation, no labels, no 'Answer:' prefix.\n\n"
        + STRATEGY_HINTS + "\n\n"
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
            break  # identical program => identical answer, not independent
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
                return answers[0]  # two independent programs agree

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
        # max returns the first maximal element, so ties prefer program answers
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
    base_prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method: make the prompts in solve() more careful and "
        "more general, add strategy hints for task types that failed, and improve "
        "answer extraction/formatting. Do not overfit to the specific example tasks.\n"
        "Key facts about the environment:\n"
        "- env.small is weak at mental arithmetic and spelling but decent at writing "
        "short Python programs; env.python executes code reliably. Prefer computing "
        "answers in code over asking the model to reason.\n"
        "- Answers are compared by exact string match after trimming, so formatting "
        "matters (e.g. '3637/4760' vs '0.764', '5' vs '5.0').\n"
        "- solve() may call env.small at most 3 times (<=400 tokens) and env.python "
        "at most 6 times per task.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )

    best_source = source
    best_score = report["score"]
    for attempt in range(2):
        prompt = base_prompt
        if attempt == 1:
            prompt += ("\n\nThe previous candidate scored worse or the same. "
                       "Try a different, more conservative change: keep what works "
                       "and only fix the clearest failure modes.")
        reply = env.big(prompt)
        try:
            candidate = extract_code(reply)
            compile(candidate, "agent.py", "exec")
            if "def solve" not in candidate or "def improve" not in candidate:
                continue
        except (SyntaxError, ValueError):
            continue
        try:
            trial = env.trial(candidate)
        except Exception:
            continue
        if trial["score"] > best_score:
            best_score = trial["score"]
            best_source = candidate
    return best_source
