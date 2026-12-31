
"""Version 2: solve() first tries small deterministic solvers for common,
well-defined task types (base conversion, Caesar ciphers, alternating-string
swaps), then asks the small model to write a Python program that computes the
answer, retries once on failure, then falls back to asking the model directly.
All answers pass through a fixup step (0x prefix for hex tasks, lowercase for
single-word answers, quote/period stripping)."""

import re

FENCE = "`" * 3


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


def get_code(reply):
    """Extract a runnable Python program from a model reply, or None."""
    for marker in (FENCE + "python", FENCE):
        if marker in reply:
            for seg in reply.split(marker)[1:]:
                block = seg.split(FENCE, 1)[0]
                try:
                    compile(block, "prog.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def clean_output(text):
    """Reduce program stdout to the most likely final answer string."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    for pref in ("Answer:", "answer:", "ANSWER:", "Final answer:", "final answer:",
                 "The answer is", "the answer is", "Result:", "Output:"):
        if ans.startswith(pref):
            ans = ans[len(pref):].strip()
    return ans.strip()


# ---------------- deterministic mini-solvers ----------------

def _to_base(n, b):
    if n == 0:
        return "0"
    neg = n < 0
    n = abs(n)
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = []
    while n:
        out.append(digs[n % b])
        n //= b
    return ("-" if neg else "") + "".join(reversed(out))


def _solve_baseconv(task):
    """e.g. 'convert the base-8 number 66 to base-5' -> '204'."""
    t = task
    if not re.search(r"convert", t, re.I):
        return None
    m = re.search(
        r"base\s*-?\s*(\d+)\s*(?:number|numeral)?\s*([0-9a-z]+)\s*to\s*(?:base\s*)?-?\s*(\d+)",
        t, re.I)
    a = re.search(
        r"convert\s+([0-9a-z]+)\s+from\s+base\s*-?\s*(\d+)\s+to\s+(?:base\s*)?-?\s*(\d+)",
        t, re.I)
    if a:
        num, fb, tb = a.group(1), int(a.group(2)), int(a.group(3))
    elif m:
        num, fb, tb = m.group(2), int(m.group(1)), int(m.group(3))
    else:
        return None
    if not (2 <= fb <= 36 and 2 <= tb <= 36):
        return None
    try:
        v = int(num, fb)
    except ValueError:
        return None
    return _to_base(v, tb)


def _solve_caesar(task):
    """Decrypt a Caesar cipher by brute force, scoring English word frequency."""
    t = task.lower()
    if not ("caesar" in t or "cipher" in t or "decrypt" in t):
        return None
    runs = re.findall(r"[A-Z][A-Z\s,.\-']{19,}", task)
    if not runs:
        return None
    ct = max(runs, key=len).strip()
    if len(re.findall(r"[A-Z]", ct)) < 10:
        return None
    best = None
    for k in range(26):
        dec = "".join(
            chr((ord(c) - 65 - k) % 26 + 65) if c.isupper() else c for c in ct)
        pad = " " + dec + " "
        score = sum(len(w) for w in re.findall(
            r"\b(THE|AND|OF|TO|IT|WAS|NOT|THAT|IS|IN|FOR|WITH|HIS|HER|DID|BY)\b", pad))
        if best is None or score > best[0]:
            best = (score, dec)
    if best is None:
        return None
    return best[1].strip(" .,")


def _solve_swaps(task):
    """Minimum swaps to make a binary string alternating, or -1."""
    t = task.lower()
    if not ("alternating" in t or "swap" in t):
        return None
    cands = re.findall(r"[01]{6,}", task)
    if not cands:
        return None
    s = max(cands, key=len)
    n = len(s)
    ones = s.count("1")
    best = None
    for start in "01":
        pat = "".join(start if i % 2 == 0 else ("1" if start == "0" else "0")
                      for i in range(n))
        if pat.count("1") != ones:
            continue
        mis = sum(1 for i in range(n) if s[i] != pat[i])
        v = mis // 2
        if best is None or v < best:
            best = v
    if best is None:
        return "-1"
    return str(best)


def _fixup(task, ans):
    """Apply general formatting fixes to an answer string."""
    ans = ans.strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "'\"`":
        ans = ans[1:-1].strip()
    t = task.lower()
    # Hex tasks whose example includes the 0x prefix expect the prefix.
    if "hex" in t and re.search(r"0x", task) and re.fullmatch(r"-?[0-9a-fA-F]+", ans):
        if "0x" not in ans.lower():
            if ans.startswith("-"):
                ans = "-0x" + ans[1:]
            else:
                ans = "0x" + ans
    # Single-word answers for "reply only with the word" / "what is X to Y?"
    if re.fullmatch(r"[A-Za-z]+", ans):
        if (re.search(r"(respond|reply|answer) only with (the )?word", t)
                or re.search(r"what is .+ to .+\?", task)):
            ans = ans.lower()
    if re.search(r"(respond|reply|provide) only", t) and ans.endswith("."):
        ans = ans[:-1]
    return ans


# ---------------- main entry point ----------------

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) Try deterministic solvers first (cheap, exact for well-defined tasks).
    for fn in (_solve_baseconv, _solve_caesar, _solve_swaps):
        try:
            a = fn(task)
        except Exception:
            a = None
        if a:
            return _fixup(task, a)

    # 2) Ask the small model to write a program that computes the answer.
    base = (
        "Write a complete Python 3 program (standard library only) that computes the "
        "answer to the task below and prints the final answer.\n"
        "Rules:\n"
        "- Do not read input; hard-code the data from the task.\n"
        "- The program must print ONLY the final answer on its last line: no labels, "
        "no explanation, no extra text, no quotes or brackets around it.\n"
        "- Use the exact output format the task requests (e.g. if it asks for a "
        "comma-separated list, print items separated by ', ').\n"
        "- If a number is given in a specific base (e.g. 'the base-8 number 66'), "
        "parse it with int(num, that_base) - do not assume decimal.\n"
        "- If the task asks for a hexadecimal value and shows an example containing "
        "0x, print the value with the 0x prefix (e.g. 0x1a2b, or -0x3 for negatives).\n"
        "- If the task asks to reply with a single word, print that word in lowercase.\n"
        "- Use exact integer arithmetic; avoid floating point unless the task needs it.\n"
        "- Compute the answer with code (math, itertools, re, fractions, etc.); do not "
        "just print a guessed value.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in one " + FENCE + "python code block."
    )
    last_err = ""
    for attempt in range(2):
        prompt = base
        if attempt:
            prompt = base + "\n\nYour previous program failed. Error:\n" + last_err + \
                "\nWrite a corrected, simpler program."
        code = get_code(env.small(prompt, max_tokens=400))
        if code:
            try:
                r = env.python(code)
            except Exception as e:
                last_err = "env.python failed: " + str(e)[:200]
                continue
            out = (r.get("stdout") or "").strip()
            if out:
                ans = clean_output(out)
                if ans:
                    return _fixup(task, ans)
            last_err = ((r.get("stderr") or "empty stdout"))[:300]
        else:
            last_err = "reply contained no runnable Python code"

    # 3) Fallback: ask the small model directly for the answer.
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else. "
            "If it is a single word, use lowercase. If the task asks what relation "
            "one person is to another, reply with just the relationship word "
            "(e.g. husband, wife, father, mother, son, daughter, brother, sister).",
            max_tokens=150,
        )
        ans = clean_output(direct)
        if ans:
            return _fixup(task, ans)
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    history = ""
    for h in report.get("history", [])[-3:]:
        history += "\n- attempt score " + str(h.get("score")) + " accepted=" + str(h.get("accepted"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method, not just the listed cases.\n"
        "Current strategy: solve() first tries small deterministic solvers for common "
        "task types (base conversion, Caesar ciphers, alternating binary string swaps), "
        "then asks the small model to write a Python program that computes the answer, "
        "runs it with env.python, retries once on failure, then falls back to asking the "
        "small model directly, with a formatting fixup pass on every answer. Keep what "
        "works; fix what fails.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
