
"""Version 2: better prompting, local solvers for common patterns, robust retries."""

import re
import itertools
import string
from fractions import Fraction

FENCE = "`" * 3


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


PROGRAM_PROMPT = """Write a complete Python 3 program (standard library only) that solves the task below. The program must print exactly one line to stdout: the final answer, formatted exactly as requested (no labels, no explanation). Compute the answer in code.

Important guidelines:
- If the task involves counting, arithmetic, probability, or combinatorics: enumerate ALL possibilities exhaustively (e.g. use itertools.product and fractions.Fraction for dice/probability questions). Never guess or approximate.
- If the task involves ciphers (Caesar, etc.): brute-force all keys and pick the one that produces readable English.
- If the task involves transforming text (reversing, sorting, encoding): do the transformation in code on the exact string given.
- Print the answer with the exact format the task requests (e.g. reduced fraction like 27/40, integer, plain text).

TASK:
"""


def run_program(code, env):
    out = env.python(code)
    text = (out.get("stdout") or "").strip()
    if not text:
        return None
    return text.splitlines()[-1].strip()


# ---------- local solvers (no small-model calls) ----------

COMMON_WORDS = set("""the and that this with have from said mr was her his she they them
there their would could these those then when what which will can not but all any
are you your for had him has its one two how who did out get see time than now
""".split())


def english_score(text):
    words = re.findall(r"[A-Za-z]+", text)
    if not words:
        return 0
    return sum(1 for w in words if w.lower() in COMMON_WORDS) / len(words)


def try_caesar(task):
    m = re.search(r"cipher(?: text)?[:\s]+([A-Za-z0-9 ,.\-!?';\"]+)", task, re.I)
    if not m or not re.search(r"caesar", task, re.I):
        return None
    ciphertext = m.group(1).strip()
    best, best_score = None, -1
    for shift in range(26):
        dec = "".join(
            chr((ord(c) - (65 if c.isupper() else 97) - shift) % 26 + (65 if c.isupper() else 97))
            if c.isalpha() else c for c in ciphertext)
        s = english_score(dec)
        if s > best_score:
            best, best_score = dec, s
    if best_score > 0:
        return best
    return None


def try_reverse(task):
    m = re.search(r"backward[s]?\s*(?:\(.*?\))?\s*[:\-]?\s*([A-Za-z]+)", task, re.I)
    if m and re.search(r"spell|reverse", task, re.I):
        return m.group(1)[::-1]
    return None


def try_math(task):
    """Simple arithmetic expression like 'What is 12 * 7?' or '... 3+4 ...'."""
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*([+\-*/x×])\s*(-?\d+(?:\.\d+)?)", task)
    if m and re.search(r"what is|calculate|compute|how much", task, re.I):
        a, op, b = float(m.group(1)), m.group(2), float(m.group(3))
        if op in "+-*/":
            try:
                v = {"+": a + b, "-": a - b, "*": a * b, "x": a * b, "×": a * b, "/": a / b}[op]
                if v == int(v):
                    return str(int(v))
                return str(v)
            except Exception:
                return None
    return None


def local_solve(task):
    for fn in (try_reverse, try_caesar, try_math):
        try:
            r = fn(task)
        except Exception:
            r = None
        if r is not None:
            return r
    return None


# ---------- program-based solving ----------

def get_code(reply):
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        return body.split(FENCE, 1)[0]
    return reply


def solve(task, env):
    # 1. Cheap local solvers first (exact, no model needed).
    local = local_solve(task)
    if local is not None:
        return local

    # 2. Ask the small model to write a program; run it; repair once.
    prompt = PROGRAM_PROMPT + task + "\n\nReply with the program in one " + FENCE + "python code block and nothing else."
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = get_code(reply)
    try:
        compile(code, "task.py", "exec")
    except (SyntaxError, ValueError):
        code = None

    if code is not None:
        ans = run_program(code, env)
        if ans is not None:
            return ans
        out = env.python(code)
        err = ((out.get("stderr") or "") + " " + (out.get("stdout") or "")).strip()
        err = (err or "program printed nothing; it must print the final answer")[-300:]
        fix = env.small(
            "This Python program was meant to solve a task but failed or gave a wrong/empty result.\n\nTASK:\n"
            + task + "\n\nPROGRAM:\n" + code + "\n\nPROBLEM:\n" + err
            + "\n\nReply with the corrected complete program in one " + FENCE
            + "python code block and nothing else.",
            temperature=0.0, max_tokens=400,
        )
        code2 = get_code(fix)
        try:
            compile(code2, "task.py", "exec")
            ans = run_program(code2, env)
            if ans is not None:
                return ans
        except (SyntaxError, ValueError):
            pass

    # 3. Direct-answer fallback (last small call).
    direct = env.small(
        "Answer this task. Reply with ONLY the final answer, exactly formatted as requested, with no explanation.\n\nTASK: " + task,
        temperature=0.0, max_tokens=400)
    text = (direct or "").strip()
    if not text:
        return local or ""
    return text.splitlines()[-1].strip()


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Constraints: at most 3 env.small calls and 6 env.python calls per task; standard library only. "
        "The small model is decent at writing short Python programs but bad at mental arithmetic and spelling, so prefer having it write programs that compute answers (enumerate exhaustively, use fractions.Fraction for probabilities). "
        "Keep cheap deterministic local solvers for common patterns (word reversal, Caesar cipher, simple arithmetic) before spending model calls.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
