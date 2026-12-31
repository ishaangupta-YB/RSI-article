
"""Version 2: deterministic handlers for common task shapes + code-first solving with validation."""

import re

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


CODE_PROMPT = (
    "Write a complete Python 3 program (standard library only) that computes the answer "
    "to the task below and prints ONLY the final answer (nothing else) on one line.\n"
    "Do all computation in code, never in your head. Be careful with exact integer arithmetic "
    "(use Python ints, //, %, bin(), format with bases, fractions.Fraction for exact probabilities).\n"
    "If the task asks for a probability, enumerate the outcome space exactly (e.g. "
    "itertools.product over all dice) and count favorable outcomes; reduce the fraction.\n"
    "If the task asks for a number in a specific base or format, format it exactly as requested.\n"
    "If the answer may be negative and the task asks for hex, print it like -0x1f using Python's hex().\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one ```python code block containing the program."
)

CODE_PROMPT2 = (
    "Write a short Python 3 program (standard library only) that solves this task and prints "
    "only the final answer on one line, in exactly the requested format.\n"
    "Compute everything in code. For counting/probability tasks enumerate all cases exactly.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one ```python code block containing the program."
)


def _clean(out):
    out = (out or "").strip()
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _ok(ans):
    """Sanity-check an answer before accepting it."""
    if not ans: return False
    if len(ans) > 250: return False
    if "\\" in ans or "```" in ans or "]" == ans.strip(): return False
    low = ans.lower()
    if low.startswith("the answer") or low.startswith("i "): return False
    return True


# ---------- deterministic handlers ----------

_COMMON = ["THE", "AND", "IS", "NO", "WITH", "OF", "TO", "IN", "IT", "THAT",
           "HAVE", "NOT", "ARE", "CONFUSION", "THERE"]


def _shift_char(c, s):
    if c.isupper():
        return chr((ord(c) - 65 - s) % 26 + 65)
    if c.islower():
        return chr((ord(c) - 97 - s) % 26 + 97)
    return c


def _caesar(task):
    m = re.search(r"(?:cipher\s+)?text\s*:\s*(.+)", task, re.I | re.S)
    if not m: return None
    seg = m.group(1).strip()
    seg = re.split(r"\.\s+(?:Provide|Respond|Answer|What|Give)", seg, flags=re.I)[0]
    seg = seg.strip()
    if seg.endswith("."): seg = seg[:-1].strip()
    if not seg or not any(c.isalpha() for c in seg): return None
    best = None
    for s in range(26):
        dec = "".join(_shift_char(c, s) for c in seg)
        up = " " + dec.upper() + " "
        score = sum(up.count(" " + w + " ") * 3 for w in _COMMON) + sum(up.count(w) for w in _COMMON)
        if best is None or score > best[0]:
            best = (score, dec)
    return best[1]


def _reverse_list(task):
    m = re.search(r"[Rr]everse (?:this|the) list of words\s*:?\s*(.+)", task, re.S)
    if not m: return None
    items = [w.strip() for w in m.group(1).strip().rstrip(".").split(",") if w.strip()]
    if not items: return None
    return ", ".join(reversed(items))


# ---------- model-based attempts ----------

def _try_code(task, env, prompt):
    reply = env.small(prompt.format(task=task))
    if "```" not in reply:
        return None
    body = reply.split("```")[1]
    if body.startswith("python"):
        body = body[6:]
    body = body.strip()
    try:
        compile(body, "prog.py", "exec")
    except (SyntaxError, ValueError):
        return None
    r = env.python(body)
    if r.get("stderr"):
        return None
    return _clean(r.get("stdout"))


def _direct(task, env):
    reply = env.small(
        task + "\n\nReply with ONLY the final answer — the shortest possible form "
        "(a single word, number, or phrase as the task requests). No sentence, no explanation, "
        "no restating of the question. If arithmetic is needed, reason briefly first, then put "
        "the final answer alone on the last line."
    )
    return _clean(reply)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.lower()

    # Deterministic handlers for task shapes we can solve exactly ourselves.
    if "caesar" in t:
        ans = _caesar(task)
        if ans and _ok(ans): return ans
    if re.search(r"reverse (this|the) list", t, re.I):
        ans = _reverse_list(task)
        if ans and _ok(ans): return ans

    # Code-first: two attempts with different prompts.
    for prompt in (CODE_PROMPT, CODE_PROMPT2):
        ans = _try_code(task, env, prompt)
        if _ok(ans): return ans

    # Direct answer as last resort.
    ans = _direct(task, env)
    if _ok(ans):
        if "one word" in t:
            words = ans.split()
            ans = words[-1].strip(".,!?;:") if words else ans
        return ans
    return ans or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "solve(task, env) may use env.small (weak LLM, max 3 calls, 400 tokens), env.python (run code, max 6 runs), "
        "and must return the exact final answer string. Prefer computing answers by running Python code rather than trusting the weak model's arithmetic. "
        "Also keep/extend deterministic handlers for task shapes that can be solved exactly in plain Python "
        "(Caesar ciphers by brute-force shift with English-word scoring, reversing/sorting word lists, etc.), "
        "and validate model output before accepting it.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
