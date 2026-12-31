
"""Version 2: solve() first tries deterministic solvers for common task types
(Caesar ciphers, base conversion, coin-flip probabilities, dice odds), then
falls back to the small model writing a Python program, with a cross-check
step that catches wrong program output. improve() rewrites the file."""

import re
from fractions import Fraction
from math import comb, gcd
from decimal import Decimal, getcontext

FENCE = "`" * 3

WORDS = (" THE ", " AND ", " HAVE ", " THAT ", " WITH ", " BEEN ", " BY THE ",
         " OF THE ", " TO THE ", " IS ", " IN ", " THESE ", " ALL ")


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
    ans = ans.strip().strip('"').strip("'").strip()
    return ans


def caesar_decrypt(text):
    """Brute-force all 26 Caesar shifts; pick the most English-looking one."""
    t = text.strip()
    best, best_score = None, -1
    for s in range(26):
        dec = []
        for c in t:
            if "A" <= c <= "Z":
                dec.append(chr((ord(c) - 65 - s) % 26 + 65))
            elif "a" <= c <= "z":
                dec.append(chr((ord(c) - 97 - s) % 26 + 97))
            else:
                dec.append(c)
        u = " " + "".join(dec).upper() + " "
        score = sum(u.count(w) for w in WORDS)
        if score > best_score:
            best_score, best = score, "".join(dec)
    return best


def to_base(n, b):
    if n == 0:
        return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        n, d = divmod(n, b)
        out.append(digits[d])
    return ("-" if neg else "") + "".join(reversed(out))


def exact_decimal(fr):
    """Exact decimal string of a Fraction, trailing zeros stripped."""
    if fr.denominator == 1:
        return str(fr.numerator)
    getcontext().prec = 50
    s = format(Decimal(fr.numerator) / Decimal(fr.denominator), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def builtin_solve(task):
    """Deterministic solvers for well-recognized task families. None if no match."""
    try:
        low = task.lower()
        # Caesar cipher decryption
        if "caesar" in low and "decrypt" in low:
            m = re.search(r"cipher text:\s*(.+?)(?:provide|reply|$)",
                          task, re.I | re.S)
            if m:
                dec = caesar_decrypt(m.group(1))
                if dec:
                    return dec.rstrip(".").strip()
        # Base conversion
        m = re.search(r"base-(\d+)\s+number\s+([0-9a-z]+)\s+to\s+base-(\d+)",
                      task, re.I)
        if m:
            n = int(m.group(2), int(m.group(1)))
            return to_base(n, int(m.group(3)))
        # Probability of exactly k heads in n fair coin flips
        m = re.search(r"exactly\s+(\d+)\s+heads?\s+in\s+(\d+)\s+fair\s+coin\s+flips",
                      task, re.I)
        if m:
            k, n = int(m.group(1)), int(m.group(2))
            return exact_decimal(Fraction(comb(n, k), 2 ** n))
        # Dice odds: "rolling X or higher" with dice like 1d20
        m = re.search(r"rolling\s+(\d+)\s+or\s+higher", task, re.I)
        dice = re.findall(r"(\d+)\s*d\s*(\d+)", task)
        if m and dice:
            dist = {0: 1}
            for cnt, faces in dice:
                for _ in range(int(cnt)):
                    nd = {}
                    for s, c in dist.items():
                        for f in range(1, int(faces) + 1):
                            nd[s + f] = nd.get(s + f, 0) + c
                    dist = nd
            total = sum(dist.values())
            target = int(m.group(1))
            fav = sum(c for s, c in dist.items() if s >= target)
            if total:
                g = gcd(fav, total)
                return "%d/%d" % (fav // g, total // g)
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    b = builtin_solve(task)
    if b is not None:
        return b
    base = (
        "Write a complete Python 3 program (standard library only) that computes the "
        "answer to the task below and prints the final answer.\n"
        "Rules:\n"
        "- Do not read input; hard-code the data from the task.\n"
        "- The program must print ONLY the final answer on its last line: no labels, "
        "no explanation, no extra text.\n"
        "- Use the exact output format the task requests (e.g. if it asks for a "
        "reduced fraction, print it as a/b; if it asks for a comma-separated list, "
        "print items separated by ', ' with no brackets or quotes).\n"
        "- If the answer is a probability or float, print its exact value (use "
        "fractions.Fraction and convert to a decimal with full precision, not a "
        "rounded approximation) unless the task says otherwise.\n"
        "- For cipher tasks, brute-force all shifts and pick the readable one.\n"
        "- For base conversions use int(x, base) and repeated divmod.\n"
        "- Compute the answer with code (math, itertools, re, fractions, etc.); do "
        "not just print a guessed value.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in one " + FENCE + "python code block."
    )
    prog_ans = None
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
                    prog_ans = ans
                    break
            last_err = ((r.get("stderr") or "empty stdout"))[:300]
        else:
            last_err = "reply contained no runnable Python code"
    if prog_ans is not None:
        # Cross-check with the model's own direct answer.
        direct = ""
        try:
            direct = clean_output(env.small(
                task + "\n\nReply with only the final answer, nothing else.",
                max_tokens=150))
        except Exception:
            pass
        if direct == prog_ans:
            return prog_ans
        if direct:
            # Disagreement: let the model arbitrate, seeing both candidates.
            arb = ""
            try:
                arb = clean_output(env.small(
                    "Task:\n" + task + "\n\nOne program computed the answer: " +
                    prog_ans + "\nAnother attempt answered: " + direct +
                    "\nWhich is the correct final answer? Reply with only the "
                    "correct answer, nothing else.", max_tokens=150))
            except Exception:
                pass
            if arb:
                return arb
            return direct
        return prog_ans
    # All program attempts failed: ask the small model directly.
    try:
        direct = clean_output(env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            max_tokens=150))
        if direct:
            return direct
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
        "Current strategy: solve() first runs deterministic solvers for common task "
        "families (Caesar ciphers, base conversion, coin-flip probabilities, dice odds), "
        "then asks the small model to write a Python program that computes the answer, "
        "runs it with env.python, retries once on failure, cross-checks the program "
        "output against the model's direct answer (with a third arbitration call on "
        "disagreement), and falls back to asking the small model directly. Keep what "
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
