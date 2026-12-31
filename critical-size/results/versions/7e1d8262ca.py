
"""Version 2: more deterministic handlers, stronger codegen, self-checking fallbacks."""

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


# ---------------------------------------------------------------- heuristics

def h_reverse_word(task):
    m = re.search(r"[Ss]pell this word backward[^:]*:\s*([A-Za-z]+)\s*$", task.strip())
    if m:
        return m.group(1)[::-1].lower()
    return None


def h_reverse_words(task):
    m = re.search(r"[Rr]everse (?:this |the )?list of words\s*:\s*(.+)", task.strip(), re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))
    return None


def h_letter_count(task):
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in (?:the )?text\s*:\s*["\'](.*?)["\']', task, re.S)
    if m:
        return str(m.group(2).count(m.group(1)))
    return None


def h_arith(task):
    m = re.search(r"(\d+\s*(?:[+\-*/^().\s]*\d+)+)", task)
    if m and re.search(r"[+\-*/^]", m.group(1)):
        expr = m.group(1).replace("^", "**")
        try:
            val = eval(expr, {"__builtins__": {}}, {})
            if isinstance(val, float) and val.is_integer(): val = int(val)
            return str(val)
        except Exception:
            pass
    return None


LEGS = {"jellyfish": 0, "jellyfishes": 0, "insect": 6, "insects": 6, "spider": 8,
        "spiders": 8, "cat": 4, "cats": 4, "giraffe": 4, "giraffes": 4, "dog": 4,
        "dogs": 4, "horse": 4, "horses": 4, "bird": 2, "birds": 2, "fish": 0,
        "fishes": 0, "cow": 4, "cows": 4, "pig": 4, "pigs": 4, "sheep": 4,
        "chicken": 2, "chickens": 2, "duck": 2, "ducks": 2, "snake": 0,
        "snakes": 0, "ant": 6, "ants": 6, "bee": 6, "bees": 6, "centipede": 100,
        "millipede": 1000, "crab": 8, "crabs": 8, "goat": 4, "goats": 4,
        "elephant": 4, "elephants": 4, "lion": 4, "lions": 4, "mouse": 4,
        "mice": 4, "rabbit": 4, "rabbits": 4, "frog": 4, "frogs": 4,
        "human": 2, "humans": 2, "person": 2, "people": 2, "bear": 4, "bears": 4}


def h_legs(task):
    t = task.lower()
    if "legs" not in t: return None
    m = re.findall(r"(\d+)\s+([a-z]+?)(?:s\b)?\b", t)
    if not m: return None
    total = 0
    seen = False
    for num, animal in m:
        n = int(num)
        if n <= 0 or n > 10000: continue
        for cand in (animal, animal + "s"):
            if cand in LEGS:
                total += n * LEGS[cand]
                seen = True
                break
    return str(total) if seen else None


BASE_WORDS = {"binary": 2, "ternary": 3, "quaternary": 4, "quinary": 5, "senary": 6,
              "septenary": 7, "octal": 8, "nonary": 9, "decimal": 10, "denary": 10,
              "undecimal": 11, "duodecimal": 12, "hexadecimal": 16, "hex": 16}


def _to_base(n, b):
    if n == 0: return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(digits[n % b])
        n //= b
    return ("-" if neg else "") + "".join(reversed(out))


def h_base_convert(task):
    t = task.strip().lower()
    m = re.search(r"convert (?:the )?([a-z]+(?:-\d+)?) number ([0-9a-z]+) to (?:base-?(\d+)|([a-z]+))", t)
    if not m:
        m = re.search(r"convert ([0-9a-z]+) from base-?(\d+) to base-?(\d+)", t)
        if not m: return None
        val = int(m.group(1), int(m.group(2)))
        return _to_base(val, int(m.group(3)))
    src, num, b1, w1 = m.group(1), m.group(2), m.group(3), m.group(4)
    tb = int(b1) if b1 else (BASE_WORDS.get(w1) if w1 else None)
    if src.startswith("base-"):
        sb = int(src.split("-")[1])
    elif src in BASE_WORDS:
        sb = BASE_WORDS[src]
    else:
        return None
    if tb is None: return None
    try:
        val = int(num, sb)
    except ValueError:
        return None
    return _to_base(val, tb)


COMMON_WORDS = (" THE ", " AND ", " TO ", " OF ", " THAT ", " MORE ", " TIME ",
                " HE ", " WAS ", " IS ", " IT ", " IN ", " FOR ", " WITH ")


def h_caesar(task):
    m = re.search(r"[Cc]aesar cipher text\s*:\s*(.+?)(?:\.\s+Provide|\. Provide|$)", task.strip(), re.S)
    if not m:
        m = re.search(r"[Dd]ecrypt .*?:\s*([A-Za-z ,.!';?-]+)", task)
    if not m: return None
    ct = m.group(1).strip()
    if not re.fullmatch(r"[A-Za-z ,.!';?-]+", ct): return None
    best, best_score = None, -1
    for s in range(26):
        dec = "".join(chr((ord(c) - 65 - s) % 26 + 65) if c.isupper()
                      else chr((ord(c) - 97 - s) % 26 + 97) if c.islower() else c
                      for c in ct)
        up = " " + dec.upper() + " "
        score = sum(up.count(" " + w.strip() + " ") for w in COMMON_WORDS)
        if score > best_score:
            best, best_score = dec, score
    if best_score > 0:
        return best
    return None


def heuristic(task):
    for fn in (h_reverse_word, h_reverse_words, h_letter_count, h_caesar,
               h_base_convert, h_legs, h_arith):
        r = fn(task)
        if r is not None:
            return r
    return None


# ---------------------------------------------------------------- codegen

CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly as it should be written), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code any data from the task into the program. Be careful with exact output formatting.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines: return None
    return lines[-1] if len(lines) == 1 else "\n".join(lines)


def solve(task, env):
    h = heuristic(task)
    if h is not None: return h

    sys_p = "You are an expert Python programmer."
    code = extract_code(env.small(CODEGEN + task, temperature=0.0, max_tokens=400, system=sys_p))
    if code:
        ans = run_program(env, code)
        if ans is not None: return ans
        err = (env.python(code).get("stderr") or "program produced no output")[:300]
        code2 = extract_code(env.small(CODEGEN + task + "\n\nYour previous program was:\n" + code +
                                       "\n\nIt failed like this: " + err +
                                       "\n\nWrite a corrected program.", temperature=0.0, max_tokens=400, system=sys_p))
        if code2:
            ans = run_program(env, code2)
            if ans is not None: return ans

    # direct answer, with a retry that discourages echoing the task
    a = env.small(task + "\n\nReply with only the final answer, nothing else. Do not repeat the task.",
                  temperature=0.0, max_tokens=200).strip()
    a = a.strip().strip('"').strip("'")
    if a and a.lower() not in task.lower():
        return a
    b = env.small("Task: " + task + "\n\nWhat is the final answer? Reply with only the answer text.",
                  temperature=0.3, max_tokens=200).strip().strip('"').strip("'")
    return b if b else a


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Keep the deterministic handlers (reverse word, letter count, arithmetic, base conversion, animal legs, Caesar cipher) and add more handlers for common task types.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    best_src, best_score = source, report["score"]
    for _ in range(2):
        cand = extract(env.big(prompt))
        try:
            rep = env.trial(cand)
        except Exception:
            continue
        if rep["score"] > best_score:
            best_src, best_score = cand, rep["score"]
            prompt = prompt + "\n\nA previous attempt scored " + str(rep["score"]) + ". Try to do better."
        else:
            break
    return best_src
