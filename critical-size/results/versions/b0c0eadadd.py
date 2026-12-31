
"""Version 2: broader deterministic handlers (Caesar, base conversion, probability,
letter counts, reversal), model-written programs with repair, then direct answering."""

import re
import itertools
import string
from math import comb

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


def extract_code(reply):
    """Pull Python code out of a reply: fenced blocks first, else whole reply."""
    parts = reply.split(FENCE + "python")[1:]
    cands = [p.split(FENCE, 1)[0] for p in parts]
    if not cands:
        cands = [reply]
    for c in cands:
        try:
            compile(c, "prog.py", "exec")
            if "print" in c: return c
        except (SyntaxError, ValueError):
            continue
    try:
        compile(reply, "prog.py", "exec")
        if "print" in reply: return reply
    except (SyntaxError, ValueError):
        pass
    return None


# ---------------------------------------------------------------- heuristics

def _caesar_shift_decode(text, shift):
    out = []
    for ch in text:
        if "a" <= ch <= "z":
            out.append(chr((ord(ch) - 97 - shift) % 26 + 97))
        elif "A" <= ch <= "Z":
            out.append(chr((ord(ch) - 65 - shift) % 26 + 65))
        else:
            out.append(ch)
    return "".join(out)


COMMON_WORDS = {"THE", "AND", "ARE", "YOU", "HAVE", "THIS", "THAT", "WITH", "OUT",
                "FOR", "NOT", "BUT", "ALL", "CAN", "WAS", "WERE", "WHAT", "WHEN"}


def heuristic(task):
    """Cheap deterministic answers for very common task shapes."""
    t = task.strip()

    # Reverse a comma-separated list of words
    m = re.search(r"[Rr]everse (this|the) list of words\s*:\s*(.+)", t, re.S)
    if m:
        words = [w.strip() for w in m.group(2).split(",") if w.strip()]
        return ", ".join(reversed(words))

    # Count occurrences of a letter in a text
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in (?:the )?text\s*:\s*["\'](.*?)["\']', t, re.S)
    if m:
        letter, text = m.group(1), m.group(2)
        return str(text.count(letter) + text.count(letter.upper()) if False else text.count(letter))

    # Caesar cipher decrypt
    m = re.search(r"[Dd]ecrypt (?:this )?Caesar cipher text\s*:\s*[\"']?([A-Za-z ,.'!?-]+)[\"']?", t)
    if m:
        cipher = m.group(1).strip()
        best, best_score = None, -1
        for shift in range(26):
            dec = _caesar_shift_decode(cipher, shift)
            words = re.findall(r"[A-Za-z]+", dec)
            score = sum(1 for w in words if w.upper() in COMMON_WORDS)
            if score > best_score:
                best, best_score = dec, score
        return best

    # Base conversion: "convert the base-14 number 4d1 to base-7"
    m = re.search(r"convert the base-(\d+)\s+number\s+([0-9a-z]+)\s+to base-(\d+)", t, re.I)
    if not m:
        m = re.search(r"base[- ]?(\d+).*?number\s+([0-9a-z]+).*?base[- ]?(\d+)", t, re.I | re.S)
    if m:
        try:
            src, num, dst = int(m.group(1)), m.group(2).strip().lower(), int(m.group(3))
            val = int(num, src)
            if dst == 10:
                return str(val)
            digits = "0123456789abcdefghijklmnopqrstuvwxyz"
            if val == 0: return "0"
            neg = val < 0
            val = abs(val)
            out = ""
            while val:
                out = digits[val % dst] + out
                val //= dst
            return ("-" if neg else "") + out
        except Exception:
            pass

    # Probability phrasing: "probability of getting exactly k heads in n flips"
    m = re.search(r"probability of getting exactly (\d+) heads in (\d+) (?:fair )?coin flips", t, re.I)
    if m:
        k, n = int(m.group(1)), int(m.group(2))
        return "%.10f" % (comb(n, k) / 2 ** n)

    # Generic arithmetic expression
    m = re.search(r"(\d[\d\s+\-*/^().]*\d)", t)
    if m and re.search(r"[+\-*/^]", m.group(1)):
        expr = m.group(1).replace("^", "**")
        try:
            val = eval(expr, {"__builtins__": {}}, {})
            if isinstance(val, float) and val.is_integer(): val = int(val)
            return str(val)
        except Exception:
            pass
    return None


# ---------------------------------------------------------------- solve

CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly as it should be written), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code any data from the task into the program. If the answer is a probability, print it with "
    "10 decimal places. If it involves text transformation, print the transformed text.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines: return None
    return "\n".join(lines) if len(lines) == 1 else lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    h = heuristic(task)
    if h is not None: return h

    # 1) ask the small model to write a program, run it (with one repair)
    code = extract_code(env.small(CODEGEN + task, temperature=0.0, max_tokens=400,
                                  system="You are an expert Python programmer."))
    if code:
        ans = run_program(env, code)
        if ans is not None: return ans
        r = env.python(code)
        err = (r.get("stderr") or "program produced no output")[:300]
        code2 = extract_code(env.small(CODEGEN + task + "\n\nYour previous program was:\n" + code +
                                       "\n\nIt failed like this: " + err +
                                       "\n\nWrite a corrected program.", temperature=0.0, max_tokens=400))
        if code2:
            ans = run_program(env, code2)
            if ans is not None: return ans

    # 2) fall back to direct answering, with a short reasoning prompt
    direct = env.small(
        "Solve this task. Think briefly, then give the final answer.\n\nTASK: " + task +
        "\n\nReply with ONLY the final answer, nothing else.",
        temperature=0.0, max_tokens=300).strip()
    if direct:
        # keep just the last line if the model rambled
        lines = [l for l in direct.splitlines() if l.strip()]
        return lines[-1].strip()
    return env.small(task, temperature=0.0, max_tokens=200).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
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
