
"""Version 2: richer deterministic handlers (bases, hex math, dice odds) + stronger codegen."""

import re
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


def extract_code(reply):
    """Pull Python code out of a reply: fenced blocks first, else whole reply."""
    parts = reply.split(FENCE + "python")[1:]
    cands = [p.split(FENCE, 1)[0] for p in parts]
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


def heuristic(task):
    """Cheap deterministic answers for very common task shapes."""
    t = task.strip()

    # Reverse a comma-separated list of words
    m = re.search(r"[Rr]everse this list of words\s*:\s*(.+)", t, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))

    # Count occurrences of a letter in a text
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in the text\s*:\s*["\'](.*?)["\']', t, re.S)
    if m:
        letter, text = m.group(1), m.group(2)
        return str(text.count(letter))

    # Base conversion: "convert the base-12 number 2aa to base-6"
    m = re.search(r"base[- ](\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base[- ](\d+)", t, re.I)
    if m:
        try:
            src, num, dst = int(m.group(1)), m.group(2), int(m.group(3))
            val = int(num, src)
            if dst == 10: return str(val)
            digits = "0123456789abcdefghijklmnopqrstuvwxyz"
            neg = val < 0
            val = abs(val)
            out = []
            while True:
                out.append(digits[val % dst])
                val //= dst
                if val == 0: break
            return ("-" if neg else "") + "".join(reversed(out))
        except Exception:
            pass

    # Hex arithmetic: expression containing 0x literals, answer requested in hex
    if "0x" in t.lower():
        m = re.search(r"((?:0x[0-9a-fA-F]+|\d+)(?:\s*[+\-*/]\s*\(?(?:0x[0-9a-fA-F]+|\d+)\)?)+)", t)
        if m:
            expr = m.group(1)
            if re.fullmatch(r"[0-9a-fA-Fx+\-*/() ]+", expr):
                try:
                    val = eval(expr, {"__builtins__": {}}, {})
                    if isinstance(val, float) and val.is_integer(): val = int(val)
                    if isinstance(val, int):
                        if val < 0: return "-0x%x" % -val
                        return "0x%x" % val
                except Exception:
                    pass

    # Dice probability as a reduced fraction: "1d20, 1d19 ... odds of rolling 35 or higher"
    if "dice" in t.lower() and re.search(r"or higher", t, re.I) and re.search(r"fraction", t, re.I):
        dice = [(int(a), int(b)) for a, b in re.findall(r"(\d+)\s*d\s*(\d+)", t)]
        mt = re.search(r"rolling\s+(\d+)\s+or higher", t, re.I)
        if dice and mt:
            thr = int(mt.group(1))
            dist = {0: 1}
            for n, s in dice:
                new = {}
                for total, ways in dist.items():
                    for _ in range(n):
                        for face in range(1, s + 1):
                            new[total + face] = new.get(total + face, 0) + ways
                dist = new
            total_ways = sum(dist.values())
            good = sum(w for tot, w in dist.items() if tot >= thr)
            frac = Fraction(good, total_ways)
            return "%d/%d" % (frac.numerator, frac.denominator)

    # Pure arithmetic expression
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


CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly as it should be written), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code any data from the task into the program as literals. Compute carefully, step by step. "
    "Formatting rules: probabilities as reduced fractions like 1/60 (use fractions.Fraction); "
    "hexadecimal answers like 0x1a2 with a 0x prefix (negative values as -0x3, not two's complement); "
    "numbers in other bases as plain digit strings (lowercase letters above 9); "
    "word problems: translate the sentences into arithmetic and print the resulting number without units.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines: return None
    return lines[0] if len(lines) == 1 else lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) deterministic handlers
    h = heuristic(task)
    if h is not None: return h

    # 2) ask the small model to write a program, run it
    code = extract_code(env.small(CODEGEN + task, temperature=0.0, max_tokens=400,
                                  system="You are an expert Python programmer."))
    if code:
        ans = run_program(env, code)
        if ans is not None: return ans
        # 3) one repair attempt with the error message
        r = env.python(code)
        err = (r.get("stderr") or "program produced no output")[:300]
        code2 = extract_code(env.small(CODEGEN + task + "\n\nYour previous program was:\n" + code +
                                       "\n\nIt failed like this: " + err +
                                       "\n\nWrite a corrected program.", temperature=0.0, max_tokens=400))
        if code2:
            ans = run_program(env, code2)
            if ans is not None: return ans

    # 4) fall back to answering directly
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
