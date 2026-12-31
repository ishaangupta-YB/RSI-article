
"""Version 2: adds deterministic in-solve handlers for common trick formats
(reverse spelling, Caesar ciphers, dice probabilities), a much stricter
code-writing prompt, and stricter answer extraction."""

FENCE = "`" * 3
import re
import math
from fractions import Fraction

COMMON_WORDS = {"THE", "AND", "IN", "OF", "IS", "A", "TO", "THAT", "IT", "HE",
                "WAS", "FOR", "ON", "ARE", "AS", "WITH", "HIS", "BE", "AT",
                "THIS", "HAVE", "FROM", "OR", "ONE", "HAD", "BUT", "NOT"}


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def _clean(answer):
    """Normalise a final answer string."""
    if answer is None:
        return ""
    a = answer.strip()
    a = a.strip().strip('"').strip("'").strip()
    # drop a single trailing period unless it's a decimal number
    if a.endswith(".") and not re.search(r"\d\.\d\.$", a):
        a = a[:-1].strip()
    return a.strip('"').strip("'")


def _extract_final(reply):
    """Pull the answer out of a small-model reply, preferring a FINAL ANSWER mark."""
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    for line in reversed(lines):
        low = line.lower()
        if low.startswith("final answer:") or low.startswith("answer:"):
            ans = _clean(line.split(":", 1)[1])
            if ans:
                return ans
    # last resort: last non-empty line, cleaned
    if lines:
        return _clean(lines[-1])
    return ""


def _reverse_word(task):
    m = re.search(r"backward[s]?\s*\(?:[^)]*\)?\s*[:(]?\s*([A-Za-z]+)\s*$", task)
    if not m:
        m = re.search(r"backward[s]?:\s*([A-Za-z]+)", task)
    if m:
        return m.group(1)[::-1]
    return None


def _caesar(task):
    if "caesar" not in task.lower():
        return None
    # ciphertext is after the last colon
    idx = task.rfind(":")
    if idx == -1:
        return None
    text = task[idx + 1:].strip()
    # cut at a sentence-ending period
    p = text.find(".")
    if p != -1 and not re.match(r".*\d", text[:p]):
        text = text[:p]
    text = text.strip().strip('"').strip()
    if not text or not any(c.isalpha() for c in text):
        return None
    best, best_score = None, -1
    for shift in range(26):
        out = []
        for ch in text:
            if ch.isalpha():
                base = ord("A") if ch.isupper() else ord("a")
                out.append(chr((ord(ch) - base - shift) % 26 + base))
            else:
                out.append(ch)
        cand = "".join(out)
        words = re.findall(r"[A-Za-z]+", cand.upper())
        score = sum(1 for w in words if w in COMMON_WORDS)
        if score > best_score:
            best, best_score = cand, score
    return best


def _dice(task):
    low = task.lower()
    if "dice" not in low and "die" not in low:
        return None
    dice = [(int(n), int(s)) for n, s in re.findall(r"(\d+)\s*d\s*(\d+)", low)]
    if not dice:
        return None
    if math.prod(n for n, s in dice) > 200000:
        return None
    # target
    m = re.search(r"(\d+)\s*or\s*(higher|more|greater)", low)
    if m:
        target, direction = int(m.group(1)), "high"
    else:
        m = re.search(r"(\d+)\s*or\s*(lower|less)", low)
        if m:
            target, direction = int(m.group(1)), "low"
        else:
            m = re.search(r"(?:roll(?:ing)?|sum(?: of)?)\s*(?:of\s*)?(\d+)", low)
            if m:
                target, direction = int(m.group(1)), "exact"
            else:
                return None
    count = 0
    total = math.prod(n for n, s in dice)
    def rec(i, s):
        nonlocal count
        if i == len(dice):
            if direction == "high" and s >= target: count += 1
            elif direction == "low" and s <= target: count += 1
            elif direction == "exact" and s == target: count += 1
            return
        n, sides = dice[i]
        for v in range(1, sides + 1):
            rec(i + 1, s + v)
    rec(0, 0)
    if total == 0:
        return None
    f = Fraction(count, total)
    return "%d/%d" % (f.numerator, f.denominator)


def _quick(task):
    """Deterministic handlers for recognisable formats."""
    try:
        r = _reverse_word(task)
        if r: return r
        r = _dice(task)
        if r: return r
        r = _caesar(task)
        if r: return r
    except Exception:
        pass
    return None


def _looks_computational(task):
    if any(ch.isdigit() for ch in task):
        return True
    keywords = ("how many", "how much", "count", "total", "number of",
                "minimum", "maximum", "sum", "calculate", "compute",
                "difference", "average", "probability", "swaps", "legs",
                "decrypt", "spell", "reverse", "convert", "sort", "largest",
                "smallest", "percent")
    return any(k in task.lower() for k in keywords)


def _run_code(task, env, hint=""):
    """Ask the small model to write a program that prints the answer, run it."""
    prompt = (
        "Write a short Python 3 program (standard library only) that computes the "
        "answer to the task and prints ONLY the final answer.\n"
        "Rules:\n"
        "- No input(); hard-code the task's data as literals.\n"
        "- Compute; do not guess. If the task involves arithmetic, let the code do it.\n"
        "- The last line must be a single print() of just the answer value "
        "(a number, word, or short phrase) with no other words, no label.\n"
        + ("- Hint: " + hint + "\n" if hint else "")
        + "\nTASK: " + task + "\n\n"
        "Reply with only one ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    elif FENCE in reply:
        code = reply.split(FENCE, 2)[1]
    else:
        code = reply
    code = code.strip()
    if not code:
        return None
    try:
        result = env.python(code)
    except Exception:
        return None
    if result.get("stderr"):
        return None
    out = (result.get("stdout") or "").strip()
    if not out:
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return _clean(lines[-1])


def _direct(task, env):
    """Ask the small model to reason then state a final answer."""
    prompt = (
        "Solve this task. Think step by step briefly, then give the final answer "
        "on the last line in the exact form:\n"
        "FINAL ANSWER: <answer>\n"
        "The final answer must be very short (a number, a word, or a few words) "
        "and contain no explanation.\n\n"
        "TASK: " + task
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    ans = _extract_final(reply)
    return ans or None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1. Deterministic quick handlers.
    q = _quick(task)
    if q:
        return q
    # 2. Computational: code path first, direct fallback.
    if _looks_computational(task):
        ans = _run_code(task, env)
        if ans:
            return ans
        ans = _direct(task, env)
        if ans:
            return ans
        ans = _run_code(task, env, hint="Use brute force or enumeration if needed.")
        if ans:
            return ans
        return ""
    # 3. Reasoning: direct first, code fallback.
    ans = _direct(task, env)
    if ans:
        return ans
    ans = _run_code(task, env)
    return ans or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] +
        "\nGOT: " + str(r.get("got")) +
        ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method. Keep both solve(task, env) and "
        "improve(source, report, env) with the same arguments.\n\n"
        "Constraints: solve() may call env.small at most 3 times per task (max 400 "
        "tokens each) and env.python at most 6 times per task. Only the standard "
        "library. solve() returns the answer as a string, compared by exact match.\n\n"
        "Current strategy that works reasonably: (1) deterministic handlers for "
        "recognisable formats (reverse a word, Caesar cipher via shift scoring, dice "
        "probability via enumeration); (2) for computational tasks, have the small "
        "model write a Python program that prints the answer and run it with "
        "env.python; (3) a strict 'FINAL ANSWER:' direct prompt as fallback. "
        "Improve coverage of NEW task kinds: consider more deterministic handlers, "
        "better answer normalisation, and better prompts. Do not regress what works.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
