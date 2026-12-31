
"""Version 2: more deterministic handlers (Caesar, hex math, legs), safer arithmetic, stronger codegen."""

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


# ---------------- deterministic handlers ----------------

ENGLISH_WORDS = set("""the be to of and a in that have it for not on with he as you do at this but his by from
they we say her she or an will my one all would there their what so up out if about who get which go me when
make can like time no just him know take people into year your good some could them see other than then now
look only come its over think also back after use two how our work first well way even new want because any
these give day most us was were is are has had""".split())


def _shift_text(text, s):
    out = []
    for c in text:
        if "A" <= c <= "Z":
            out.append(chr((ord(c) - 65 - s) % 26 + 65))
        elif "a" <= c <= "z":
            out.append(chr((ord(c) - 97 - s) % 26 + 97))
        else:
            out.append(c)
    return "".join(out)


def caesar(task):
    m = re.search(r"caesar", task, re.I)
    if not m: return None
    m2 = re.search(r"(?:text|cipher|message)\s*:\s*(.+)", task, re.S | re.I)
    if not m2: return None
    text = m2.group(1).strip().strip(".").strip()
    if not re.search(r"[A-Za-z]", text): return None
    best, best_score = None, -1
    for s in range(26):
        dec = _shift_text(text, s)
        score = sum(1 for w in re.findall(r"[A-Za-z]+", dec) if w.lower() in ENGLISH_WORDS)
        if score > best_score:
            best, best_score = dec, score
    return best


def singular(w):
    if w.endswith("ies"): return w[:-3] + "y"
    if w.endswith("es") and (w.endswith("ses") or w.endswith("xes") or w.endswith("zes")
                             or w.endswith("ches") or w.endswith("shes")):
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss"): return w[:-1]
    return w


LEGS = {}
for _n in "giraffe dog cat horse cow pig sheep goat lion tiger bear fox rabbit deer elephant zebra donkey camel mouse rat squirrel monkey panda wolf crocodile alligator frog turtle dinosaur deer".split():
    LEGS[_n] = 4
for _n in "chicken duck bird human person penguin ostrich eagle sparrow crow owl goose turkey emu".split():
    LEGS[_n] = 2
for _n in "ant bee wasp fly firefly cricket grasshopper beetle butterfly moth dragonfly mosquito termite cockroach ladybug locust cicada aphid bug".split():
    LEGS[_n] = 6
for _n in "spider tarantula scorpion octopus".split():
    LEGS[_n] = 8
for _n in "crab lobster shrimp".split():
    LEGS[_n] = 10
for _n in "fish snake worm snail jellyfish slug eel".split():
    LEGS[_n] = 0
LEGS["starfish"] = 5
LEGS["centipede"] = 100


def legs(task):
    if not re.search(r"how many legs", task, re.I): return None
    total, found = 0, False
    for n, name in re.findall(r"(\d+)\s+([A-Za-z]+)", task):
        key = singular(name.lower())
        if key in LEGS:
            total += int(n) * LEGS[key]
            found = True
    return str(total) if found else None


def hexmath(task):
    if "0x" not in task.lower(): return None
    m = re.search(
        r"[\(]{0,2}\s*0x[0-9a-fA-F]+(?:\s*(?:<<|>>|[+\-*/&|^%])\s*[\(]{0,2}\s*0x[0-9a-fA-F]+\s*[\)]{0,2})+[\)]{0,2}",
        task)
    if not m: return None
    expr = m.group(0).strip()
    if not re.search(r"(?:<<|>>|[+\-*/&|^%])", expr): return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, bool): return None
    return hex(val)


def arith(task):
    if "0x" in task.lower(): return None
    best = None
    for m in re.finditer(r"\d[\d.,]*(?:\s*(?:\*\*|[+\-*/^%])\s*\(?\s*\d[\d.,]*\s*\)?)+", task):
        cand = m.group(0)
        if best is None or len(cand) > len(best): best = cand
    if not best: return None
    expr = best.replace("^", "**").replace(",", "")
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, float):
        if val.is_integer(): val = int(val)
        else: return str(val)
    return str(val)


def letter_count(task):
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in (?:the )?(?:text|word|phrase|sentence)\s*[:\-]?\s*["\']?(.+?)["\']?\s*$', task, re.S)
    if m:
        return str(m.group(2).count(m.group(1)))
    return None


def word_reverse(task):
    m = re.search(r"[Rr]everse (?:this )?(?:the )?list of words\s*:\s*(.+)", task, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))
    return None


def word_sort(task):
    m = re.search(r"[Ss]ort (?:this |the )?list of words\s*:\s*(.+)", task, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(sorted(words))
    return None


def heuristic(task):
    for fn in (hexmath, caesar, legs, letter_count, word_reverse, word_sort, arith):
        try:
            r = fn(task)
        except Exception:
            r = None
        if r is not None:
            return r
    return None


# ---------------- model-written programs ----------------

CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly as it should be written), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code any data from the task into the program. Compute exactly: use integers or fractions.Fraction, "
    "never floating point, and reduce any fraction to lowest terms. "
    "If the answer is a probability or odds, print it as a reduced fraction like 3/7 unless told otherwise.\n\nTASK: "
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
    return env.small(task + "\n\nReply with only the final answer, nothing else. "
                           "If it requires calculation, compute it carefully step by step and then "
                           "print only the final answer.",
                     temperature=0.0, max_tokens=300).strip()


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
