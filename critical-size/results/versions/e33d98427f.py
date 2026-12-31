
"""Version 3: solve() first tries deterministic handlers for task types it can
compute exactly in its own code (letter counting, base conversion), then asks
the small model to write and run a Python program, with retries and a direct
fallback. Answer cleaning is stricter: it strips sentence scaffolding and
extracts bare numbers when the task clearly wants one. improve() shows the big
model the improvement history and asks it to refine the general method."""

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
    "- Probability of exactly k heads in n fair coin flips = math.comb(n, k) / 2**n.\n"
    "- To convert a number from base b to base B: int(s, b) then repeatedly divide by B;\n"
    "  digits above 9 are lowercase letters a-z (int(s, b) accepts them)."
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


_NUM_TASK = re.compile(
    r"\b(how many|how much|what is the probability|what fraction|calculate|compute|"
    r"how old|what is the (?:sum|total|difference|product|value|result|number))\b",
    re.I,
)


def _clean(out, numeric_hint=False):
    """Take the last non-empty line, drop prefixes and scaffolding, and if the
    task clearly wants a number, extract the last number from a sentence."""
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    low = ans.lower()
    for pref in ("answer:", "the answer is", "answer is", "result:", "final answer:",
                 "so the answer is", "therefore", "thus"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
            low = ans.lower()
    # If the line is still a sentence, keep only the part after the last "is"/"=".
    for sep in (" = ", " is: ", " is ", ": "):
        idx = ans.lower().rfind(sep)
        if idx != -1 and idx + len(sep) < len(ans):
            tail = ans[idx + len(sep):].strip()
            if tail:
                ans = tail
    ans = ans.strip()
    # Strip wrapping quotes if the model echoed a string literal.
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
    ans = ans.rstrip(".").strip()
    # If a number was clearly requested but the answer is still a long phrase,
    # pull out the last numeric token.
    if numeric_hint and len(ans.split()) > 2:
        nums = re.findall(r"-?\d+(?:\.\d+)?(?:/\d+)?", ans)
        if nums:
            ans = nums[-1]
    return ans


def _count_letters(task):
    """Deterministically count a letter in a quoted text, if the task matches."""
    m = re.search(r'letter\s+["\']?([A-Za-z])["\']?', task, re.I)
    if not m or "how many times" not in task.lower():
        return None
    letter = m.group(1)
    texts = re.findall(r'["\']([^\'"\n]{5,})["\']', task)
    if not texts:
        return None
    text = max(texts, key=len)
    if letter.isupper():
        return str(text.count(letter))
    return str(text.lower().count(letter.lower()))


def _base_convert(task):
    """Deterministically convert a number between bases, if the task matches."""
    m = re.search(
        r"base[- ](\d+)\s*(?:number\s+)?([0-9a-z]+)\s*to\s*(?:base[- ])?(\d+)", task, re.I
    )
    if not m:
        return None
    b, num, t = int(m.group(1)), m.group(2), int(m.group(3))
    if b == t or not (2 <= b <= 36) or not (2 <= t <= 36):
        return None
    try:
        val = int(num, b)
    except ValueError:
        return None
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if val == 0:
        return "0"
    out = []
    while val:
        out.append(digits[val % t])
        val //= t
    return "".join(reversed(out))


def _program_prompt(task):
    return (
        "Write a complete Python 3 program (standard library only) that computes the answer to the task below.\n"
        "Rules:\n"
        "- The program must not read input.\n"
        "- It must print exactly one line: only the final answer value, in the exact format the task asks for, and nothing else.\n"
        "  For example: if the task says 'Answer with a single word', print just that word; if it asks for a\n"
        "  number, print just the number (never a sentence like 'The answer is ...'); if it asks for a\n"
        "  comma-separated list, print just the list (match its spacing rules exactly).\n"
        "- Work out the logic in comments first, then print the answer. Double-check the reasoning.\n"
        "- Use exact arithmetic where relevant: math.comb, math.factorial, fractions.Fraction, integer arithmetic.\n"
        "- For probabilities asked as reduced fractions, use fractions.Fraction. For decimals, print the decimal.\n"
        "- For base conversions use int(s, from_base) and repeated division; for letter counting use .lower().count().\n"
        "- If the task is not a calculation, the program can simply print the answer as a string literal,\n"
        "  but the string must be exactly the answer in the requested format.\n\n"
        "Facts that may help:\n" + KNOWLEDGE + "\n\n"
        "TASK: " + task + "\n\nReply with the program in one " + FENCE + "python code block."
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) Deterministic handlers computed directly, no model calls.
    for handler in (_count_letters, _base_convert):
        try:
            ans = handler(task)
        except Exception:
            ans = None
        if ans is not None:
            return ans
    numeric_hint = bool(_NUM_TASK.search(task))
    # 2) Ask the small model to write and run a program.
    code = _extract_block(env.small(_program_prompt(task)))
    if code:
        r = env.python(code)
        out = (r.get("stdout") or "").strip()
        if out:
            return _clean(out, numeric_hint)
        # One retry: show the error and ask for a fixed program.
        fix_prompt = (
            "This Python program was meant to answer a task but has a bug.\n\n"
            "TASK: " + task + "\n\nPROGRAM:\n" + FENCE + "python\n" + code + "\n" + FENCE +
            "\n\nERROR:\n" + ((r.get("stderr") or "the program printed nothing")[:400]) +
            "\n\nReply with the fixed program in one " + FENCE + "python code block. "
            "It must still print exactly one line: only the answer value, in the exact format the task asks for."
        )
        code2 = _extract_block(env.small(fix_prompt))
        if code2:
            r2 = env.python(code2)
            out2 = (r2.get("stdout") or "").strip()
            if out2:
                return _clean(out2, numeric_hint)
    # 3) Fallback: answer directly with the small model, with strict formatting.
    direct = env.small(
        task + "\n\nReply with only the final answer value, in the exact format the task asks for "
        "(a single word if it asks for a single word, just the number if it asks for a number, "
        "just the list if it asks for a list). No extra words, no sentence, no explanation."
    )
    return _clean(direct, numeric_hint)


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
        "The current solve() first tries deterministic handlers (letter counting, base conversion) computed directly in solve()'s own code,\n"
        "then asks a small model to write a Python program, runs it with env.python, retries once on failure, and falls back to answering directly.\n"
        "Keep that general shape and make it more robust. Ideas: more deterministic handlers for common exact-answer task types\n"
        "(date arithmetic, simple combinatorics, unit conversions, word/character statistics), better prompts and answer cleaning,\n"
        "a knowledge base for facts the small model gets wrong, stricter output-format handling, better use of the limited\n"
        "small-model (max 3) and python (max 6) calls, a smarter improve().\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nHISTORY:\n" + hist_txt
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
