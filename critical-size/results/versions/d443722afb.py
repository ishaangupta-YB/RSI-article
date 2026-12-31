
"""Version 2, self-improved. Deterministic handlers + program synthesis + focused fallbacks."""

import re

FENCE = "`" * 3

CODE_PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to the task below and prints exactly the final answer (and nothing else) on the "
    "last line of stdout.\n"
    "Rules:\n"
    "- The program must print the answer; do not explain.\n"
    "- Compute carefully; do not guess. Use exact arithmetic where possible.\n"
    "- If the answer is a number, print it plainly (no words, no commas).\n"
    "- If the answer is text, print it exactly as required.\n"
    "- If the task is impossible / no valid answer, print -1 or the word the task asks for.\n\n"
    "TASK: {task}\n\n"
    "Reply with only one ```python code block containing the program."
)

FIX_PROMPT = (
    "Your program for the task below failed or gave a wrong-looking result.\n"
    "TASK: {task}\n\nPROGRAM:\n{code}\n\nSTDOUT:\n{out}\nSTDERR:\n{err}\n\n"
    "Write a corrected short Python 3 program that prints only the final answer. "
    "Reply with only one ```python code block."
)

DIRECT_PROMPT = (
    "Answer the task below. Reply with only the final answer, nothing else.\n\nTASK: {task}"
)

RELATION_PROMPT = (
    "Read the family/relationship facts, then answer the question with ONE relationship "
    "word (such as: wife, husband, mother, father, son, daughter, brother, sister, "
    "grandmother, grandfather, grandson, granddaughter, aunt, uncle, niece, nephew, "
    "cousin, mother-in-law, father-in-law, daughter-in-law, son-in-law).\n"
    "Reply with only that one word.\n\nTASK: {task}"
)


def extract(reply):
    """Find the file in a reply."""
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


def extract_code(reply):
    """Extract a python code block from a reply (whole block if unterminated)."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        return reply.strip()
    first = parts[0]
    if FENCE in first:
        return first.split(FENCE, 1)[0]
    return first.strip()


def clean_answer(text):
    """Trim program stdout down to a likely answer line."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else text.strip()


def _num(s):
    return int(s.replace(",", ""))


def deterministic(task, env):
    """Handle common task shapes exactly, in Python, without the small model."""
    t = task.strip()
    low = t.lower()

    # Reverse a list of words.
    if "reverse" in low and "list of words" in low:
        tail = t.split(":")[-1]
        words = [w.strip() for w in tail.replace(".", "").split(",") if w.strip()]
        if len(words) > 1:
            return ", ".join(reversed(words))

    # Spell a word backward.
    if low.startswith("spell") and "backward" in low:
        target = t.split()[-1].strip("?.!:,\"'")
        if target and target.lower() not in ("this", "word", "backward"):
            return target[::-1]

    # Count 1 bits in a binary representation.
    if "binary" in low:
        m = re.search(r"number\s+([\d,]+)", low)
        if m:
            try:
                return str(bin(_num(m.group(1))).count("1"))
            except ValueError:
                pass

    # Simple one-operation arithmetic.
    m = re.search(
        r"what is\s+(-?[\d,]+(?:\.\d+)?)\s*([+\-*/x*])\s*(-?[\d,]+(?:\.\d+)?)", low
    )
    if m:
        try:
            a = float(m.group(1).replace(",", ""))
            b = float(m.group(3).replace(",", ""))
            op = m.group(2)
            if op == "+":
                r = a + b
            elif op == "-":
                r = a - b
            elif op in ("*", "x"):
                r = a * b
            else:
                r = a / b
            if r == int(r):
                return str(int(r))
            return str(r)
        except (ValueError, ZeroDivisionError):
            pass

    # Count occurrences of a letter/substring inside a quoted string.
    m = re.search(r"how many.*?(?:letter|times).*?[\"']([^\"']+)[\"'].*?[\"'](.+?)[\"']", low)
    if m:
        needle, hay = m.group(1), m.group(2)
        return str(hay.count(needle))

    # Family relationship questions: use a focused prompt instead of a program.
    if re.search(r"what is \w+ to \w+", low) and any(
        k in low
        for k in ("married", "child", "sister", "brother", "mother", "father",
                  "son", "daughter", "wife", "husband", "grandparent", "grandchild")
    ):
        return "REL:" + env.small(RELATION_PROMPT.format(task=task), max_tokens=60).strip()

    return None


def solve(task, env):
    """Answer one task: exact handlers first, then a synthesized program, then direct."""
    det = deterministic(task, env)
    if det is not None:
        if det.startswith("REL:"):
            ans = det[4:].strip()
            if ans and " " not in ans:
                return ans
        else:
            return det

    # Have the small model write a program, run it, read the answer.
    code = extract_code(env.small(CODE_PROMPT.format(task=task), max_tokens=400))
    run = env.python(code)
    if not run["stderr"].strip() and run["stdout"].strip():
        return clean_answer(run["stdout"])

    # One repair attempt.
    fix = FIX_PROMPT.format(task=task, code=code, out=run["stdout"], err=run["stderr"])
    code2 = extract_code(env.small(fix, max_tokens=400))
    run2 = env.python(code2)
    if not run2["stderr"].strip() and run2["stdout"].strip():
        return clean_answer(run2["stdout"])

    # Last resort: ask the small model directly.
    direct = env.small(DIRECT_PROMPT.format(task=task), max_tokens=100)
    return direct.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    history = ""
    for h in report.get("history", [])[-3:]:
        history += "\nATTEMPT (accepted=" + str(h.get("accepted")) + ") score=" + str(
            h.get("score")
        )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the GENERAL method, not just the listed cases: add robust "
        "deterministic handlers for common task shapes (word games, counting, lists, "
        "dates, simple logic), make the program-synthesis path more reliable, and make "
        "the fallbacks smarter. Keep solve() fast: at most 3 small-model calls and 6 "
        "python runs per task.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
