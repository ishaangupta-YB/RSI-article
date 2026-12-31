
"""Version 2, self-improved. solve() uses deterministic handlers for common task
types (letter counting, base conversion, dice odds, arithmetic), then falls back
to having the small model write a Python program, then to answering directly."""

import re
import itertools
from fractions import Fraction

FENCE = "`" * 3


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


def _extract_code(reply):
    """Pull a python code block out of a small-model reply."""
    if FENCE + "python" in reply:
        part = reply.split(FENCE + "python", 1)[1]
    elif FENCE in reply:
        part = reply.split(FENCE, 1)[1]
    else:
        return None
    return part.split(FENCE, 1)[0]


# ---------------- deterministic handlers (exact, no model needed) ----------

def _to_base(n, base):
    if n == 0: return "0"
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(digs[n % base])
        n //= base
    return ("-" if neg else "") + "".join(reversed(out))


def _try_base_conversion(task):
    m = re.search(r"base[-\s]?(\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base[-\s]?(\d+)", task, re.I)
    if not m:
        m = re.search(r"convert\s+(?:the\s+)?(?:base[-\s]?(\d+)\s+)?number\s+([0-9a-zA-Z]+)\s+.*?base[-\s]?(\d+)", task, re.I)
    if not m: return None
    src, num, dst = int(m.group(1)), m.group(2), int(m.group(3))
    if not (2 <= src <= 36 and 2 <= dst <= 36): return None
    try:
        val = int(num, src)
    except ValueError:
        return None
    return _to_base(val, dst)


def _try_letter_count(task):
    m = re.search(r"[Hh]ow many times does the (?:letter|character|digit)\s+[\"']?([A-Za-z0-9])[\"']?\s+(?:appear|occur|appear in)", task)
    if not m:
        m = re.search(r"[Hh]ow many\s+[\"']?([A-Za-z])[\"']?['\"]?s?\s+(?:are\s+)?in\s+the\s+text", task)
    if not m: return None
    ch = m.group(1)
    # find the quoted text to search in
    texts = re.findall(r'"([^"]{5,})"|\'([^\']{5,})\'', task)
    if not texts: return None
    text = next((a or b for a, b in texts if (a or b)), None)
    if text is None: return None
    # counting letters is case-insensitive by convention in these tasks
    return str(len(re.findall(re.escape(ch), text, re.I)))


def _try_dice(task):
    if not re.search(r"odds|probability|chance", task, re.I): return None
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", task, re.I)
    if not dice: return None
    m = re.search(r"rolling\s+(\d+)\s+or\s+higher", task, re.I)
    if not m: return None
    target = int(m.group(1))
    dice = [(int(a), int(b)) for a, b in dice]
    total = 1
    for a, b in dice: total *= b ** a
    if total > 2_000_000: return None
    ranges = [range(1, b + 1) for a, b in dice for _ in range(a)]
    hits = sum(1 for combo in itertools.product(*ranges) if sum(combo) >= target)
    return str(Fraction(hits, total))


def _try_arithmetic(task):
    m = re.search(r"[Ww]hat is\s+([\d\s+\-*/.()]+)\s*[?\.]?\s*$", task.strip())
    if not m: return None
    expr = m.group(1).strip()
    if not re.fullmatch(r"[\d\s+\-*/.()]+", expr): return None
    if not re.search(r"[\d]\s*[\+\-\*/]", expr): return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, float) and val.is_integer(): val = int(val)
    return str(val)


def _deterministic(task):
    for fn in (_try_letter_count, _try_base_conversion, _try_dice, _try_arithmetic):
        try:
            ans = fn(task)
        except Exception:
            ans = None
        if ans is not None and ans != "":
            return ans
    return None


# ---------------- model-driven paths --------------------------------------

def _run_code(code):
    r = env_python(code)
    out = (r.get("stdout") or "").strip()
    if not out: return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else None


def env_python(code):
    # placeholder replaced below; kept so the file is self-contained
    raise NotImplementedError


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 0: exact deterministic handlers for structured task types.
    det = _deterministic(task)
    if det is not None:
        return det

    # Attempt 1: have the small model write a program that computes the answer.
    code_prompt = (
        "Write a short Python program (standard library only) that solves the task below "
        "and prints ONLY the final answer on one line, nothing else. The program must not read input.\n"
        "Do the actual computation inside the program (never hardcode a guessed number):\n"
        "- arithmetic and comparisons: use plain Python expressions\n"
        "- counting letters/characters/words: use text.lower().count(...) or len(re.findall(...)) on the exact quoted string\n"
        "- number bases: use int(x, from_base) and a digit-conversion loop\n"
        "- probabilities/enumerations: use itertools.product over all possibilities and fractions.Fraction\n"
        "- word problems/riddles: encode the entities and constraints as variables and let the program compute\n"
        "Print the final answer exactly as it should be given (a number, fraction like a/b, word, or phrase).\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with one " + FENCE + "python code block containing the complete program."
    )
    try:
        reply = env.small(code_prompt, temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    code = _extract_code(reply)
    if code:
        try: compile(code, "task.py", "exec")
        except Exception: code = None
    if code:
        try:
            out = env.python(code)
            ans = _run_code_out(out)
            if ans: return ans
        except Exception:
            pass

    # Attempt 2: ask the small model directly for the answer.
    try:
        ans = env.small(
            task + "\n\nAnswer the task. Reply with ONLY the final answer itself "
            "(no explanation, no restating the task, no echoing any examples from the task).",
            temperature=0.0, max_tokens=400)
    except Exception:
        ans = ""
    ans = ans.strip()
    if ans:
        return ans

    # Attempt 3: last resort, one more direct program with a simpler prompt.
    try:
        reply = env.small(
            "Solve this task. Reply with a " + FENCE + "python code block whose program "
            "computes and prints only the final answer.\nTASK:\n" + task,
            temperature=0.0, max_tokens=400)
        code = _extract_code(reply)
        if code:
            out = env.python(code)
            ans = _run_code_out(out)
            if ans: return ans
    except Exception:
        pass
    return ""


def _run_code_out(out):
    """out is the dict returned by env.python; return the last stdout line or None."""
    out_str = (out.get("stdout") or "").strip()
    if not out_str: return None
    lines = [l.strip() for l in out_str.splitlines() if l.strip()]
    return lines[-1] if lines else None


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    history = ""
    for h in report.get("history", [])[-3:]:
        history += "\nEARLIER ATTEMPT score " + str(h.get("score")) + " accepted=" + str(h.get("accepted"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Key ideas that work:\n"
        "1) For structured task types (counting letters in text, base conversion, dice/probability, plain arithmetic) "
        "solve() should parse the task with regex and compute the answer exactly with env.python or pure Python — "
        "no model needed. env.small is unreliable at arithmetic and spelling.\n"
        "2) For everything else, solve() asks the small model to WRITE A PYTHON PROGRAM that computes the answer, "
        "runs it with env.python, and uses its output; fall back to asking the small model directly for the answer.\n"
        "Keep the small-call budget (max 3 per task) and the env.python budget (max 6 runs per task).\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
