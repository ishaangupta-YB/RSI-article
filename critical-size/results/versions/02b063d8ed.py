
"""Version 2: adds fast built-in local handlers for common task shapes (counting,
Caesar, base conversion, hex arithmetic, reversal), then falls back to having
env.small write a Python program, then to asking env.small directly."""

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


def _clean(text):
    """Trim a model reply down to a bare answer string."""
    text = text.strip().strip('"').strip("'")
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return ""
    for l in reversed(lines):
        if len(l) <= 80 and not l.endswith(":") and not l.lower().startswith(("the answer", "answer:", "final answer")):
            return l.strip(" .").strip('"')
    return lines[-1].strip(" .").strip('"')


def _to_base(n, b):
    if n == 0: return "0"
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(digs[n % b]); n //= b
    return ("-" if neg else "") + "".join(reversed(out))


def _caesar(text):
    """Try all shifts, pick the one giving the most English-looking text."""
    words = ["the", "and", "that", "was", "of", "to", "in", "is", "it", "for", "with", "which", "a"]
    low = text.lower()
    best, bestscore = None, -1
    for s in range(1, 26):
        dec = "".join(chr((ord(c) - 97 - s) % 26 + 97) if c.isalpha() and c.islower()
                      else chr((ord(c) - 65 - s) % 26 + 65) if c.isalpha() else c
                      for c in text)
        score = sum(low.count(" " + w + " ") for w in words)
        # rescore with decrypted text
        score = sum((" " + w + " ") in (" " + dec.lower() + " ") or (" " + w) in dec.lower() for w in words)
        if score > bestscore:
            bestscore, best = score, dec
    return best if bestscore > 0 else None


def _local(task):
    """Deterministic handlers for common task shapes. Return None if no match."""
    t = task.strip()
    # Reverse a word
    m = re.search(r"[Ss]pell (?:this|the) word backward.*?:\s*(\S+)\s*$", t)
    if m: return m.group(1)[::-1]
    # Count a letter
    m = re.search(r'[Hh]ow many times does the letter "([^"]+)" appear in the text:\s*(.+)', t, re.S)
    if m:
        letter = m.group(1)
        body = m.group(2).strip().strip('"').strip("'")
        if len(letter) == 1: return str(body.count(letter))
        return str(body.count(letter))
    # Count 1 bits
    m = re.search(r"[Hh]ow many 1 bits.*?number\s+(\d+)", t)
    if m: return str(bin(int(m.group(1))).count("1"))
    # Base conversion
    m = re.search(r"base-(\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base-(\d+)", t, re.I)
    if m:
        fb, num, tb = int(m.group(1)), m.group(2), int(m.group(3))
        try: return _to_base(int(num, fb), tb)
        except ValueError: pass
    # Caesar cipher
    m = re.search(r"Caesar cipher text:\s*(.+?)(?:\.\s+Provide|Provide|$)", t, re.S)
    if m:
        ct = m.group(1).strip()
        if re.fullmatch(r"[A-Za-z\s.,;:'!\-]+", ct):
            dec = _caesar(ct)
            if dec: return dec
    # Hex arithmetic
    if re.search(r"hex(?:a|adeci|deci)?mal value", t, re.I) or "0x" in t:
        for line in reversed([l.strip() for l in t.splitlines() if l.strip()]):
            if "0x" in line and re.fullmatch(r"[0-9a-fA-FxX()\s+\-*<>&|^~]+", line):
                try:
                    v = eval(line, {"__builtins__": {}}, {})
                    if isinstance(v, int):
                        return ("-0x%x" % -v) if v < 0 else ("0x%x" % v)
                except Exception:
                    pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 0: fast deterministic handlers, no model calls.
    try:
        ans = _local(task)
        if ans is not None: return ans
    except Exception:
        pass
    # Strategy 1: have the small model write a Python program that computes the answer.
    prog_prompt = (
        "Write a short Python program (standard library only) that solves this task "
        "and prints the final answer with print(). No input(), no arguments, no explanation.\n\n"
        "TASK: " + task + "\n\n"
        "Reply with only the program in one " + FENCE + "python code block."
    )
    py_runs = 0
    for attempt in range(2):
        reply = env.small(prog_prompt, temperature=0.0 if attempt == 0 else 0.4, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        code = parts[0].split(FENCE, 1)[0] if parts else None
        if not code:
            continue
        try:
            result = env.python(code)
        except Exception:
            continue
        py_runs += 1
        out = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
        if out:
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            return lines[-1].strip().strip('"')
        if err and py_runs < 6:
            prog_prompt = (
                "Write a short Python program (standard library only) that solves this task "
                "and prints the final answer with print(). No input(), no arguments.\n\n"
                "TASK: " + task + "\n\n"
                "A previous attempt failed. Its stderr was:\n" + err[:300] +
                "\n\nReply with only the fixed program in one " + FENCE + "python code block."
            )
    # Strategy 2: ask the small model directly for the answer.
    reply = env.small(task + "\n\nReply with only the final answer, nothing else.", max_tokens=400)
    return _clean(reply)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    right = [r for r in report["results"] if r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r["got"] or ("ERROR: " + str(r.get("error")))) for r in wrong)
    okcases = "\n".join("TASK: " + r["task"][:120] for r in right)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method, not just these cases.\n"
        "Constraints solve() must respect: at most 3 env.small calls per task (each max 400 tokens), at most 6 env.python runs per task.\n"
        "Current best strategy: first try fast deterministic local handlers for common task shapes (letter counting, reversing words, base conversion, Caesar cipher, hex arithmetic, bit counting), then have env.small write a Python program that computes the answer and run it with env.python, retrying on failure, and finally fall back to asking env.small directly. Consider when to skip the program and answer directly (e.g. plain wording questions), and how to extract the answer reliably.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nTASKS THAT PASSED:\n" + okcases
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
