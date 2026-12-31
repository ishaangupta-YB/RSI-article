
"""Version 1: Compute answers with Python when possible, fall back to the small model."""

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


# ---------- helpers for solve() ----------

def _try_exec(env, code, stdin=""):
    """Run code, return stdout stripped, or None on error/empty."""
    try:
        r = env.python(code, stdin)
        out = (r.get("stdout") or "").strip()
        err = (r.get("stderr") or "").strip()
        if err and not out:
            return None
        return out
    except Exception:
        return None


def _attempt_arith(task, env):
    """Detect an arithmetic/hex/binary expression and evaluate it in Python."""
    import re
    # Look for a line that is basically one big expression of numbers and operators.
    # Handles hex 0x..., binary 0b..., decimal, parens, + - * / // % ** << >> & | ^ ~
    lines = task.splitlines()
    for line in lines:
        s = line.strip()
        if not s:
            continue
        # Must contain at least one operator or be a pure number with hex/binary prefix
        if not re.search(r"[+\-*/%()<>~&|^]", s):
            continue
        # Reject lines with lots of words (likely prose)
        words = re.findall(r"[A-Za-z]+", s)
        # allow hex digits a-f and b, and common keywords? Be strict: only allow 0x/0b prefixes letters
        stripped = re.sub(r"0[xX][0-9a-fA-F]+", "", s)
        stripped = re.sub(r"0[bB][01]+", "", stripped)
        bad_words = re.findall(r"[A-Za-z]+", stripped)
        if bad_words:
            continue
        # Looks like an expression. Evaluate it.
        code = "print(repr(" + s + "))"
        out = _try_exec(env, code)
        if out is None:
            continue
        # Normalize: if it's an int, format appropriately.
        # If original used hex literals, prefer hex output.
        if out.startswith("0x") or out.startswith("-0x"):
            return out
        # Try to interpret as int and check context
        try:
            val = eval(out)
        except Exception:
            return out
        if isinstance(val, int):
            # If the task mentions hexadecimal, output hex
            low = task.lower()
            if "hexadecimal" in low or "hex" in low:
                return hex(val) if val >= 0 else "-" + hex(-val)
            return str(val)
        return out
    return None


def _attempt_popcount(task, env):
    """Detect 'how many 1 bits' tasks."""
    import re
    m = re.search(r"binary representation of the number\s+([0-9]+)", task, re.I)
    if not m:
        m = re.search(r"number of\s+1\s*bits?[^0-9]*?([0-9]+)", task, re.I)
    if not m:
        return None
    n = int(m.group(1))
    return str(bin(n).count("1"))


def _attempt_base_convert(task, env):
    """Detect 'convert X from base A to base B' tasks."""
    import re
    # Pattern: convert the <baseA> number <digits> to base-<B>
    m = re.search(
        r"convert\s+(?:the\s+)?([A-Za-z]+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base[-\s]?(\d+)",
        task, re.I)
    if not m:
        # alternate: "convert <digits> from base <A> to base <B>"
        m2 = re.search(
            r"convert\s+([0-9a-zA-Z]+)\s+from\s+base[-\s]?(\d+)\s+to\s+base[-\s]?(\d+)",
            task, re.I)
        if m2:
            digits, from_base, to_base = m2.group(1), int(m2.group(2)), int(m2.group(3))
        else:
            return None
    else:
        from_name, digits, to_base = m.group(1).lower(), m.group(2), int(m.group(3))
        name_map = {"binary": 2, "octal": 8, "decimal": 10, "hexadecimal": 16, "hex": 16, "base": None}
        if from_name in name_map and name_map[from_name] is not None:
            from_base = name_map[from_name]
        else:
            mm = re.search(r"(\d+)", from_name)
            if mm:
                from_base = int(mm.group(1))
            else:
                return None

    # Convert
    try:
        val = int(digits, from_base)
    except Exception:
        return None
    if to_base < 2 or to_base > 36:
        return None
    alphabet = "0123456789abcdefghijklmnopqrstuvwxyz"
    if val == 0:
        return "0"
    neg = val < 0
    val = abs(val)
    out = ""
    while val:
        val, r = divmod(val, to_base)
        out = alphabet[r] + out
    return ("-" if neg else "") + out


def _attempt_min_swaps_alternating(task, env):
    """Detect min-swap-to-alternate-binary-string tasks."""
    import re
    if "alternating" not in task.lower() or "swap" not in task.lower():
        return None
    # Find the binary string
    m = re.search(r"binary string alternating:\s*([01]+)", task, re.I)
    if not m:
        m = re.search(r"binary string[^:]*:\s*([01]+)", task, re.I)
    if not m:
        # try any long 0/1 run
        m = re.search(r"\b([01]{6,})\b", task)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    zeros = s.count("0")
    ones = s.count("1")
    # For alternating, counts must differ by at most 1
    if abs(zeros - ones) > 1:
        return "-1"
    def mismatches(pattern):
        return sum(1 for i in range(n) if s[i] != pattern[i])
    # Two candidate patterns: starting with '0' and starting with '1'
    best = None
    for start in ("0", "1"):
        pat = "".join(start if i % 2 == 0 else ("1" if start == "0" else "0") for i in range(n))
        # Count mismatches at even and odd positions
        m_even = sum(1 for i in range(0, n, 2) if s[i] != pat[i])
        m_odd = sum(1 for i in range(1, n, 2) if s[i] != pat[i])
        # For a valid pattern, mismatches at even positions must equal mismatches at odd
        # (each swap fixes one of each)
        # Actually: total mismatches must be even, and swaps = total/2
        total = m_even + m_odd
        # Check pattern is feasible given counts
        pat_zeros = pat.count("0")
        if pat_zeros != zeros and abs(pat_zeros - zeros) != 0:
            # counts don't match this pattern
            if pat_zeros != zeros:
                continue
        if total % 2 != 0:
            continue
        swaps = total // 2
        if best is None or swaps < best:
            best = swaps
    if best is None:
        return "-1"
    return str(best)


def _attempt_general_code(task, env):
    """Ask the small model to write a short Python program to solve the task."""
    prompt = (
        "Write a short Python program that reads the problem below from stdin "
        "(the full task text) and prints the answer.\n"
        "Reply with ONLY the Python code, no explanation, no markdown fences.\n\n"
        "TASK:\n" + task + "\n\nCODE:"
    )
    try:
        code = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    if not code:
        return None
    # Strip possible fences
    c = code.strip()
    if c.startswith("```"):
        c = c.split("\n", 1)[1] if "\n" in c else c
        if c.rstrip().endswith("```"):
            c = c.rstrip()[:-3]
    try:
        compile(c, "gen.py", "exec")
    except Exception:
        return None
    out = _try_exec(env, c, stdin=task)
    if out:
        # take last non-empty line
        lines = [l for l in out.splitlines() if l.strip()]
        if lines:
            return lines[-1].strip()
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1. popcount
    a = _attempt_popcount(task, env)
    if a is not None:
        return a
    # 2. base conversion
    a = _attempt_base_convert(task, env)
    if a is not None:
        return a
    # 3. min swaps alternating
    a = _attempt_min_swaps_alternating(task, env)
    if a is not None:
        return a
    # 4. arithmetic expression
    a = _attempt_arith(task, env)
    if a is not None:
        return a
    # 5. ask small model to write a program
    a = _attempt_general_code(task, env)
    if a is not None:
        return a
    # 6. fall back to asking the small model directly
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
