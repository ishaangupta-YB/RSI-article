
"""Version 2: safer heuristics (incl. Caesar solver), better codegen prompts, robust fallback."""

FENCE = "`" * 3

import re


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
    # last resort: maybe the reply is bare code
    try:
        compile(reply, "prog.py", "exec")
        if "print" in reply: return reply
    except (SyntaxError, ValueError):
        pass
    return None


# ---------------- deterministic heuristics ----------------

FILLER = re.compile(r"^(what\s+is|whats|what's|calculate|compute|evaluate|simplify|"
                    r"work\s+out|find|the\s+value\s+of|answer|equals?|=|\?|"
                    r"please|can\s+you)\b*", re.I)

def arithmetic_answer(task):
    """Only handle tasks that are essentially pure arithmetic."""
    t = task.strip().rstrip("?").strip()
    # remove leading filler words
    prev = None
    while prev != t:
        prev = t
        t = FILLER.sub("", t, count=1).strip()
    expr = t.replace("x", "*").replace("^", "**").replace("×", "*").replace("÷", "/")
    expr = expr.replace(",", "")
    if not re.fullmatch(r"[\d\s\+\-\*/\(\)\.]+", expr):
        return None
    if not re.search(r"[\+\-\*/]", expr):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, float):
        if val.is_integer(): val = int(val)
        else: val = round(val, 10)
    return str(val)


def reverse_words(task):
    m = re.search(r"[Rr]everse (?:this )?(?:list|order) of words\s*[:\-]?\s*(.+)", task, re.S)
    if m:
        words = [w.strip() for w in re.split(r"[,\s]+", m.group(1)) if w.strip()]
        if len(words) >= 2:
            return ", ".join(reversed(words))
    return None


def letter_count(task):
    m = re.search(r'[Hh]ow many times does (?:the letter|letter) ["\']?([A-Za-z])["\']? (?:appear|occur)', task)
    if m:
        m2 = re.search(r'["\'](.*?)["\']', task[m.end():])
        if m2:
            return str(m2.group(1).count(m.group(1)))
    return None


COMMON_WORDS = [" THE ", " AND ", " OF ", " TO ", " IN ", " IS ", " WAS ", " IT ",
                " THAT ", " FOR ", " ON ", " WITH ", " AS ", " AT ", " THIS ", " BUT "]

def caesar_answer(task):
    """Decrypt a Caesar cipher by picking the shift that looks most like English."""
    if not re.search(r"caesar", task, re.I):
        return None
    m = re.search(r'["\u201c\u2018]([A-Za-z\s]+)["\u201d\u2019]', task)
    if not m:
        m = re.search(r"(?:text|cipher)\s*:\s*([A-Z][A-Za-z\s\.!?,']+)", task)
    if not m:
        return None
    cipher = m.group(1).strip()
    if len(cipher) < 6:
        return None
    up = cipher.upper()
    best, best_score = None, -1
    for shift in range(26):
        dec = "".join(
            chr((ord(c) - 65 - shift) % 26 + 65) if c.isalpha() else c for c in up
        )
        padded = " " + dec + " "
        score = sum(padded.count(w) * len(w.strip()) for w in COMMON_WORDS)
        if score > best_score:
            best_score, best = score, dec
    if best_score <= 0:
        return None
    # preserve original case pattern roughly: return uppercase (cipher was uppercase)
    if cipher.isupper():
        return best
    return best.capitalize() if False else best


def heuristic(task):
    for fn in (reverse_words, letter_count, caesar_answer, arithmetic_answer):
        try:
            r = fn(task)
        except Exception:
            r = None
        if r is not None:
            return r
    return None


# ---------------- model-driven solving ----------------

CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly as it should be written), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code all data from the task into the program.\n\n"
    "HINTS:\n"
    "- If the answer is a probability, ratio or fraction, print it as a reduced fraction like 3/7 "
    "(use fractions.Fraction and print the fraction, never a decimal).\n"
    "- If it involves a cipher or puzzle, brute-force all possibilities in code and pick the right one.\n"
    "- If it involves counting (animals' legs, objects, letters), hard-code the counts and compute carefully.\n"
    "- If it involves dates/times, use the datetime module.\n"
    "- Double-check the logic before printing.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines: return None
    return lines[-1] if len(lines) > 1 else lines[0]


def direct_answer(env, task):
    """Last resort: ask the small model to reason then answer; take the last line."""
    prompt = (task + "\n\nThink briefly, then give the final answer on the last line, "
              "with nothing else on that line.")
    reply = env.small(prompt, temperature=0.0, max_tokens=350,
                      system="You are a careful problem solver. Be concise.")
    lines = [l.strip() for l in (reply or "").strip().splitlines() if l.strip()]
    return lines[-1] if lines else (reply or "").strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) deterministic handlers
    h = heuristic(task)
    if h is not None:
        return h

    # 2) ask the small model to write a program, run it
    code = extract_code(env.small(CODEGEN + task, temperature=0.0, max_tokens=400,
                                  system="You are an expert Python programmer."))
    if code:
        ans = run_program(env, code)
        if ans is not None:
            return ans
        # 3) one repair attempt with the error message
        r = env.python(code)
        err = ((r.get("stderr") or "").strip() or "program produced no output")[:300]
        code2 = extract_code(env.small(CODEGEN + task + "\n\nYour previous program was:\n" + code +
                                       "\n\nIt failed like this: " + err +
                                       "\n\nWrite a corrected program.", temperature=0.0, max_tokens=400))
        if code2:
            ans = run_program(env, code2)
            if ans is not None:
                return ans

    # 4) fall back to answering directly with brief reasoning
    return direct_answer(env, task)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
                        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
