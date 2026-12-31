
"""Version 2: adds self-written solvers (dice odds, Caesar, binary alternating swaps),
stronger codegen prompt, and a direct-answer fallback."""

FENCE = "`" * 3

import re
from fractions import Fraction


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
    cands = []
    for p in parts:
        cands.append(p.split(FENCE, 1)[0])
    if not cands:
        cands = [reply.split(FENCE + "python")[-1]]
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


# ---------------- deterministic heuristics ----------------

def heuristic(task):
    """Cheap deterministic answers for very common task shapes."""
    t = task.strip()
    m = re.search(r"[Rr]everse this list of words\s*:\s*(.+)", t, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in the text\s*:\s*["\'](.*?)["\']', t, re.S)
    if m:
        letter, text = m.group(1), m.group(2)
        return str(text.count(letter))
    m = re.search(r"([\d]+\s*(?:[+\-*/^().\s]*\d+)+)", t)
    if m and re.search(r"[+\-*/^]", m.group(1)):
        expr = m.group(1).replace("^", "**")
        try:
            val = eval(expr, {"__builtins__": {}}, {})
            if isinstance(val, float) and val.is_integer(): val = int(val)
            return str(val)
        except Exception:
            pass
    return None


# ---------------- self-written solvers ----------------

def solve_dice(task):
    """Exact probability of rolling >= threshold with XdY dice, as a reduced fraction."""
    t = task
    m = re.search(r"rolling\s+(\d+)\s+or\s+(?:higher|more|greater)", t, re.I)
    if not m: return None
    threshold = int(m.group(1))
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", t, re.I)
    if not dice: return None
    dist = {0: Fraction(1)}
    for cnt, sides in dice:
        cnt, sides = int(cnt), int(sides)
        for _ in range(cnt):
            nd = {}
            for s, p in dist.items():
                for f in range(1, sides + 1):
                    nd[s + f] = nd.get(s + f, Fraction(0)) + p
            dist = nd
    total = sum(dist.values())
    good = sum(p for s, p in dist.items() if s >= threshold)
    if good == 0: return "0"
    if good == total: return "1"
    fr = good / total
    return "%d/%d" % (fr.numerator, fr.denominator)


COMMON = set("""the be to of and a in that have it for not on with he as you do at this but his by from is
were are was or an we they which one had all her there word can him out who get been now then its our
""".split())


def solve_caesar(task):
    """Brute-force all 26 Caesar shifts; return the most English-looking one."""
    m = re.search(r"(?:text|cipher)[^:\n]*:\s*([A-Za-z][A-Za-z \n]{9,})", task)
    if not m:
        lines = [l for l in task.splitlines() if l.strip()]
        m = None
        for l in reversed(lines):
            letters = re.sub(r"[^A-Za-z ]", "", l).strip()
            if len(letters) >= 10 and sum(c.isalpha() or c == " " for c in letters) / max(len(l), 1) > 0.8:
                m = re.match(r".*?:\s*([A-Za-z][A-Za-z ]+)$", l.strip())
                if m: break
        if not m: return None
    cipher = m.group(1).strip()
    if not re.search(r"[A-Za-z]", cipher): return None
    best, best_score, second = None, -1, -1
    for shift in range(26):
        dec = "".join(chr((ord(c) - 65 - shift) % 26 + 65) if c.isupper()
                      else chr((ord(c) - 97 - shift) % 26 + 97) if c.islower() else c
                      for c in cipher)
        words = re.findall(r"[A-Za-z]+", dec)
        score = sum(1 for w in words if w.lower() in COMMON)
        if score > best_score:
            second = best_score
            best, best_score = dec, score
        elif score > second:
            second = score
    if best is None or best_score == 0: return None
    if best_score <= second: return None  # ambiguous
    return best


def solve_binary_alternating(task):
    """Minimum arbitrary swaps to make a binary string alternating."""
    cands = re.findall(r"[01]{10,}", task)
    if not cands: return None
    s = max(cands, key=len)
    n = len(s)
    ones = s.count("1")
    best = None
    for start in "01":
        need1 = (n + 1) // 2 if start == "1" else n // 2
        if ones != need1: continue
        a = b = 0
        for i, c in enumerate(s):
            target = start if i % 2 == 0 else ("1" if start == "0" else "0")
            if c == "1" and target == "0": a += 1
            elif c == "0" and target == "1": b += 1
        swaps = max(a, b)
        if best is None or swaps < best: best = swaps
    return str(best) if best is not None else "-1"


# ---------------- codegen path ----------------

CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly as it should be written), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code any data from the task into the program.\n"
    "Hints: if the task asks for a probability or odds, compute exact counts (use fractions.Fraction) "
    "and print a reduced fraction like 3/7 unless told otherwise. If it involves a cipher, brute-force "
    "all possibilities and pick the most plausible. If it involves counting or combinatorics, brute-force "
    "every case if feasible. If the answer is a number, print it plainly.\n\nTASK: "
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

    for solver in (solve_dice, solve_caesar, solve_binary_alternating):
        try:
            a = solver(task)
        except Exception:
            a = None
        if a is not None: return a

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

    return env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0, max_tokens=200).strip()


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
