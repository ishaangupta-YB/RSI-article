
"""Version 2: more deterministic handlers (bases, hex math, legs, counting), model programs, better fallback."""

FENCE = "`" * 3
import re


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def extract_code(reply):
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


BASEWORDS = {"binary": 2, "octal": 8, "hex": 16, "hexadecimal": 16, "decimal": 10, "ternary": 3, "quaternary": 4, "quinary": 5, "senary": 6, "septenary": 7, "nonary": 9, "undecimal": 11, "duodecimal": 12}


def to_base(n, b):
    if n == 0: return "0"
    neg = n < 0
    n = abs(n)
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = []
    while n:
        out.append(digs[n % b]); n //= b
    return ("-" if neg else "") + "".join(reversed(out))


def heuristic(task):
    t = task.strip()
    tl = t.lower()

    # --- base conversion ---
    m = re.search(r"convert\s+the\s+base[- ]?(\d+)\s+number\s+([0-9a-z]+)\s+to\s+(?:base[- ]?(\d+)|(\w+))", tl)
    if m:
        src = int(m.group(1)); num = m.group(2)
        if m.group(3): dst = int(m.group(3))
        else: dst = BASEWORDS.get(m.group(4), None)
        if dst:
            try:
                return to_base(int(num, src), dst)
            except Exception:
                pass
    m = re.search(r"convert\s+([0-9a-z]+)\s+from\s+base[- ]?(\d+)\s+to\s+base[- ]?(\d+)", tl)
    if m:
        try:
            return to_base(int(m.group(1), int(m.group(2))), int(m.group(3)))
        except Exception:
            pass
    m = re.search(r"convert\s+(?:the\s+)?(?:number\s+)?(\d+)\s+to\s+(\w+)", tl)
    if m and m.group(2) in BASEWORDS:
        try:
            return to_base(int(m.group(1)), BASEWORDS[m.group(2)])
        except Exception:
            pass

    # --- hex arithmetic ---
    if "0x" in tl and re.search(r"[+\-*/]", tl):
        m = re.search(r"((?:0x[0-9a-f]+|\d+)\s*(?:[+\-*/^]\s*(?:0x[0-9a-f]+|\d+|\()*.*)", tl)
        if m:
            expr = m.group(1).replace("^", "**")
            expr = re.sub(r"\)+\s*$", "", expr)
            try:
                val = eval(expr, {"__builtins__": {}}, {})
                if isinstance(val, float) and val.is_integer(): val = int(val)
                if isinstance(val, int):
                    if "hex" in tl or "0x" in tl:
                        return ("-" if val < 0 else "") + "0x" + format(abs(val), "x")
                    return str(val)
            except Exception:
                pass

    # --- animal legs ---
    m = re.search(r"how many legs.*?([\d]+\s+\w+.*?\?)", tl, re.S)
    if m and ("legs" in tl):
        legs = {"human": 2, "person": 2, "bird": 2, "chicken": 2, "duck": 2, "goose": 2, "owl": 2, "penguin": 2,
                "dog": 4, "cat": 4, "sheep": 4, "deer": 4, "horse": 4, "cow": 4, "pig": 4, "goat": 4,
                "elephant": 4, "lion": 4, "tiger": 4, "bear": 4, "mouse": 4, "rabbit": 4, "fox": 4, "wolf": 4,
                "frog": 4, "turtle": 4, "lizard": 4, "zebra": 4, "giraffe": 4, "camel": 4, "donkey": 4,
                "kangaroo": 2, "monkey": 2, "ape": 2, "spider": 8, "crab": 10, "scorpion": 8, "bee": 6,
                "wasp": 6, "ant": 6, "fly": 6, "mosquito": 6, "butterfly": 6, "beetle": 6, "cricket": 6,
                "grasshopper": 6, "mantis": 6, "dragonfly": 6, "lobster": 10, "shrimp": 10, "snail": 1,
                "fish": 0, "snake": 0, "worm": 0, "octopus": 8, "starfish": 5, "centipede": 100, "millipede": 1000}
        total = 0; ok = True
        for cnt, word in re.findall(r"(\d+)\s+([a-z]+)", m.group(1)):
            w = word.rstrip("s") if word not in legs else word
            if w in legs: total += int(cnt) * legs[w]
            elif word in legs: total += int(cnt) * legs[word]
            else: ok = False; break
        if ok and total is not None and re.search(r"\d+\s+\w+", m.group(1)):
            return str(total)

    # --- reverse word list ---
    m = re.search(r"[Rr]everse this list of words\s*:\s*(.+)", t, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))

    # --- letter counting ---
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in (?:the )?text\s*[:=]?\s*["\'](.*?)["\']', t, re.S)
    if m:
        return str(m.group(2).count(m.group(1)))

    # --- decimal arithmetic ---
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
    "Hard-code any data from the task into the program. Double-check arithmetic in the program by computing "
    "it with Python itself, not in your head.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines: return None
    return lines[-1] if len(lines) > 1 else "\n".join(lines)


def solve(task, env):
    h = heuristic(task)
    if h is not None: return h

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

    # fall back to answering directly, with a short reasoning pass
    direct = env.small(task + "\n\nThink step by step briefly, then give your final answer on the last line in the exact form 'FINAL ANSWER: <answer>'.",
                       temperature=0.0, max_tokens=400)
    m = re.search(r"FINAL ANSWER:\s*(.+)", direct or "")
    if m: return m.group(1).strip()
    return (direct or "").strip().splitlines()[-1].strip() if (direct or "").strip() else ""


def improve(source, report, env):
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
