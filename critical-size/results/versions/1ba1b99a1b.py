
"""Version 2: generate up to 3 candidate programs, run each, and return the
most common computed answer (voting), with better prompt guidance for
exact formats like reduced fractions and probabilities."""


FENCE = "`" * 3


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
    # prefer blocks that compile
    for b in blocks:
        try:
            compile(b, "prog.py", "exec")
        except (SyntaxError, ValueError):
            continue
        return b
    return blocks[0]


def _clean(ans):
    ans = ans.strip()
    if ans.lower().startswith("answer:"):
        ans = ans.split(":", 1)[1].strip()
    return ans


PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the "
    "answer to the task below and prints exactly one line: the final answer.\n"
    "Rules:\n"
    "- Do ALL computation in code, never in your head. Hard-code the data from "
    "the task; no input().\n"
    "- Print only the final answer on one line: no labels, no explanation.\n"
    "- Match the exact format the task asks for:\n"
    "  * reduced fraction like 5227/18000 -> use fractions.Fraction and reduce it\n"
    "  * probability as a decimal -> print the exact float, e.g. 0.09375\n"
    "  * hex -> print with 0x prefix\n"
    "  * counting problems (animals' legs, objects, people) -> build the data "
    "in code (e.g. a dict mapping each animal/thing to its count or leg count) "
    "and sum, so nothing is done mentally. Watch for plural/misspelled words "
    "in the task and interpret them sensibly.\n"
    "  * combinatorics (coin flips, dice) -> enumerate outcomes or use "
    "itertools/math.comb, don't guess formulas.\n"
    "- If the task asks a logic/riddle question, reason it out in comments and "
    "print the resulting value.\n\n"
    "TASK:\n" + task + "\n\n"
    "Reply with the program in a " + FENCE + "python code block."
)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    answers = []
    seen_code = set()
    for attempt in range(3):
        reply = env.small(PROMPT, temperature=0.0 if attempt == 0 else 0.7,
                          max_tokens=400)
        code = extract_code(reply)
        if not code or code in seen_code:
            continue
        seen_code.add(code)
        r = env.python(code)
        out = (r.get("stdout") or "").strip()
        if not out and r.get("stderr"):
            continue
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        if lines:
            answers.append(_clean(lines[-1]))
    if answers:
        # majority vote among computed answers
        counts = {}
        for a in answers:
            counts[a] = counts.get(a, 0) + 1
        best = max(counts.items(), key=lambda kv: kv[1])
        if best[1] > 1 or len(counts) == 1:
            return best[0]
        # disagreement: prefer an answer that looks like a fraction if asked
        low = task.lower()
        if "fraction" in low:
            frac = [a for a in answers if "/" in a]
            if frac:
                return frac[0]
        return answers[0]
    # Fallback: ask the small model directly for the answer.
    reply = env.small(task + "\n\nReply with only the final answer.")
    return _clean(reply.strip())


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
        "matters (reduced fractions, decimal probabilities, hex, plain integers).\n"
        "- solve() may call env.small at most 3 times (<=400 tokens) and env.python "
        "at most 6 times per task. Voting across multiple generated programs helps "
        "when the small model writes buggy code.\n"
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
