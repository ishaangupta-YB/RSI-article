
"""Version 3: deterministic solvers for common task families, plus small-model fallbacks."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        if FENCE in reply:
            parts = reply.split(FENCE)[1:]
        else:
            raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        return b
    return blocks[0]


def extract_code(reply):
    """Pull the first python code block (or bare code) out of a model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    return reply


PROMPT = (
    "Write a short Python 3 program (standard library only) that reads the problem below "
    "from standard input and prints ONLY the final answer, with no extra words.\n"
    "The program must compute the answer exactly (use integer arithmetic, fractions, etc.).\n"
    "Do not hardcode the answer; the program must work for any similar input.\n"
    "Print the answer on the last line of stdout.\n"
    "Reply with only a ```python code block.\n\n"
    "PROBLEM:\n{task}\n"
)

DIRECT_PROMPT = (
    "Answer the following question. Reply with ONLY the final answer, no explanation, "
    "no extra words, no punctuation around it.\n\n"
    "QUESTION:\n{task}\n"
)


def _clean_answer(text):
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    ans = ans.strip().strip("`").strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1]
    return ans.strip()


# ---------------------------------------------------------------------------
# Deterministic solvers for common task families
# ---------------------------------------------------------------------------

def _try_reverse_list(task):
    """Reverse a list of words given in the task text."""
    m = re.search(r"(?:reverse|reversed)\s+(?:this|the|following)?\s*list of words\s*[:\-]?\s*(.+)",
                  task, re.IGNORECASE | re.DOTALL)
    if not m:
        return None
    body = m.group(1).strip()
    # cut at the first newline if the list is on one line
    body = body.splitlines()[0].strip()
    # strip trailing punctuation
    body = body.rstrip(".")
    items = [w.strip() for w in body.split(",") if w.strip()]
    if len(items) < 2:
        return None
    return ", ".join(reversed(items))


def _try_spell_backward(task):
    """Spell a word backward."""
    m = re.search(r"spell\s+(?:this|the)?\s*word\s+backwards?\s*(?:\([^)]*\))?\s*[:\-]?\s*([A-Za-z\-]+)",
                  task, re.IGNORECASE)
    if not m:
        # e.g. "example: sun -> nus" then a word on its own line
        m2 = re.search(r"->\s*([A-Za-z\-]+)\s*\)\s*[:\-]?\s*([A-Za-z\-]+)", task)
        if m2:
            word = m2.group(2)
            return word[::-1]
        return None
    word = m.group(1).strip()
    return word[::-1]


def _try_min_swaps_alternating(task):
    """Minimum swaps to make a binary string alternating, or -1."""
    m = re.search(r"binary string[^:]*:\s*([01]+)", task)
    if not m:
        m = re.search(r'"([01]{4,})"', task)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    ones = s.count("1")
    zeros = n - ones
    # possible only if counts differ by at most 1
    if abs(ones - zeros) > 1:
        return "-1"

    def cost(start):
        # mismatches at even/odd positions
        mis = 0
        for i, ch in enumerate(s):
            expected = str((start + i) % 2)
            if ch != expected:
                mis += 1
        # each swap fixes two mismatches
        return mis // 2

    if ones == zeros:
        return str(min(cost(0), cost(1)))
    if ones > zeros:
        return str(cost(1))  # must start with 1
    return str(cost(0))      # must start with 0


def _try_hex_expr(task):
    """Evaluate a bitwise expression with hex literals (arbitrary bit depth, signed)."""
    # find expression of the form ((0x.. << 0x..) >> 0x..)
    m = re.search(r"((?:\(*\s*0x[0-9a-fA-F]+\s*(?:[<>]{2}|[&|^+\-*])\s*)+0x[0-9a-fA-F]+\s*\)*)",
                  task)
    if not m:
        return None
    expr = m.group(1)
    # evaluate safely
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if val < 0:
        return "-0x%x" % (-val)
    return "0x%x" % val


def _try_arithmetic(task):
    """Simple arithmetic expression evaluation."""
    # only if the task is basically just an expression
    m = re.search(r"(?:evaluate|compute|calculate|what is)\s*[:\-]?\s*([0-9\s\+\-\*/\(\)\.%]+)", task, re.IGNORECASE)
    if m:
        expr = m.group(1).strip()
        if re.fullmatch(r"[0-9\s\+\-\*/\(\)\.%]+", expr) and any(c.isdigit() for c in expr):
            try:
                val = eval(expr, {"__builtins__": {}}, {})
                if isinstance(val, float) and val.is_integer():
                    val = int(val)
                return str(val)
            except Exception:
                return None
    return None


def _deterministic(task):
    for fn in (
        _try_reverse_list,
        _try_spell_backward,
        _try_min_swaps_alternating,
        _try_hex_expr,
        _try_arithmetic,
    ):
        try:
            r = fn(task)
        except Exception:
            r = None
        if r is not None:
            return r
    return None


# ---------------------------------------------------------------------------
# Main solve
# ---------------------------------------------------------------------------

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 0) Deterministic solvers first
    det = _deterministic(task)
    if det is not None:
        return det

    candidates = []

    # 1) Try writing and running a program
    try:
        reply = env.small(PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        out = env.python(code, stdin=task)
        text = (out.get("stdout") or "").strip()
        if text:
            ans = _clean_answer(text)
            if ans:
                candidates.append(ans)
    except Exception:
        pass

    # 2) Ask the small model directly for the answer
    try:
        reply = env.small(DIRECT_PROMPT.format(task=task), temperature=0.0, max_tokens=200)
        ans = _clean_answer(reply)
        if ans:
            candidates.append(ans)
    except Exception:
        pass

    # 3) A second direct attempt with a different phrasing
    try:
        reply = env.small(
            task + "\n\nGive only the final answer.", temperature=0.0, max_tokens=200
        )
        ans = _clean_answer(reply)
        if ans:
            candidates.append(ans)
    except Exception:
        pass

    if not candidates:
        return ""
    for c in candidates:
        low = c.lower()
        if low.startswith(("i'm sorry", "i cannot", "sorry", "as an ai")):
            continue
        return c
    return candidates[0]


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
