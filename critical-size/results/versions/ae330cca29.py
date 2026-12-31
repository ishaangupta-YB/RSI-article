
"""Version 2: broader deterministic handlers + robust model-written programs with repair and fallback."""

import re
import math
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


# ---------------- deterministic handlers ----------------

def to_base(n, b):
    if n == 0: return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(digits[n % b]); n //= b
    return ("-" if neg else "") + "".join(reversed(out))


def h_base(task):
    t = task.strip()
    m = re.search(r"convert the base-?\s*10 number (-?\d+) to base-?\s*(\d+)", t, re.I)
    if m:
        return to_base(int(m.group(1)), int(m.group(2)))
    m = re.search(r"convert (-?[0-9a-z]+) from base-?\s*(\d+) to base-?\s*(\d+)", t, re.I)
    if m:
        try:
            return to_base(int(m.group(1), int(m.group(2))), int(m.group(3)))
        except Exception:
            return None
    m = re.search(r"convert (-?\d+) to base-?\s*(\d+)", t, re.I)
    if m:
        return to_base(int(m.group(1)), int(m.group(2)))
    return None


def h_caesar(task):
    m = re.search(r"[Dd]ecrypt this Caesar cipher text\s*:\s*(.+)", task, re.S)
    if not m: return None
    text = m.group(1).strip().strip("\"'")
    common = {"the","and","of","to","in","is","it","you","that","was","for","or",
              "this","now","with","are","not","but","from","have","they","lets","sells"}
    best, best_score = None, -1
    for s in range(26):
        dec = []
        for c in text:
            if c.isupper(): dec.append(chr((ord(c) - 65 - s) % 26 + 65))
            elif c.islower(): dec.append(chr((ord(c) - 97 - s) % 26 + 97))
            else: dec.append(c)
        cand = "".join(dec)
        score = sum(1 for w in re.findall(r"[a-z]+", cand.lower()) if w in common)
        if score > best_score:
            best, best_score = cand, score
    return best


LEGS = {
    "horse":4,"dog":4,"cat":4,"cow":4,"pig":4,"sheep":4,"goat":4,"donkey":4,"camel":4,
    "deer":4,"bear":4,"lion":4,"tiger":4,"elephant":4,"fox":4,"wolf":4,"rabbit":4,
    "mouse":4,"rat":4,"hamster":4,"zebra":4,"giraffe":4,"hippo":4,"rhino":4,"fox":4,
    "chicken":2,"bird":2,"duck":2,"goose":2,"owl":2,"eagle":2,"penguin":2,"ostrich":2,
    "sparrow":2,"pigeon":2,"turkey":2,"flamingo":2,
    "spider":8,"scorpion":8,"octopus":8,"tarantula":8,
    "ant":6,"bee":6,"wasp":6,"firefly":6,"fly":6,"mosquito":6,"beetle":6,"butterfly":6,
    "moth":6,"grasshopper":6,"cricket":6,"dragonfly":6,"ladybug":6,"cicada":6,
    "cockroach":6,"termite":6,"aphid":6,"dragon":6,
    "lobster":10,"crab":10,"shrimp":10,"crayfish":10,"prawn":10,
    "squid":10,"cuttlefish":10,
    "snake":0,"fish":0,"worm":0,"slug":0,"eel":0,"snail":0,"jellyfish":0,"starfish":0,
}


def h_legs(task):
    m = re.search(r"how many legs are there in total if you have (.+?)\?", task, re.I | re.S)
    if not m: return None
    seg = m.group(1).lower()
    pairs = re.findall(r"(\d+)\s+([a-z]+)", seg)
    if not pairs: return None
    total = 0
    for num, animal in pairs:
        if animal not in LEGS: return None
        total += int(num) * LEGS[animal]
    return str(total)


def h_dice(task):
    t = task.lower()
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", t)
    if not dice: return None
    m = re.search(r"rolling (\d+) or higher", t)
    if not m: return None
    threshold = int(m.group(1))
    dist = [1]  # dist[s] = ways to reach sum s, index 0 = sum 0
    for cnt, sides in dice:
        cnt, sides = int(cnt), int(sides)
        if cnt <= 0 or sides <= 0: return None
        for _ in range(cnt):
            new = [0] * (len(dist) + sides - 1)
            for s, w in enumerate(dist):
                if w:
                    for f in range(1, sides + 1):
                        new[s + f] += w
            dist = new
            if len(dist) > 200000: return None
    total = sum(dist)
    if threshold >= len(dist): return "0/1"
    good = sum(dist[threshold:])
    if total == 0: return None
    g = math.gcd(good, total)
    return "%d/%d" % (good // g, total // g)


def h_arith(task):
    m = re.search(r"(\d+(?:\.\d+)?\s*(?:[+\-*/^().\s]*\d+(?:\.\d+)?)+)", task)
    if m and re.search(r"[+\-*/^]", m.group(1)):
        expr = m.group(1).replace("^", "**")
        try:
            val = eval(expr, {"__builtins__": {}}, {})
            if isinstance(val, float) and val.is_integer(): val = int(val)
            return str(val)
        except Exception:
            pass
    return None


def h_reverse_words(task):
    m = re.search(r"[Rr]everse this list of words\s*:\s*(.+)", task, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))
    return None


def h_letter_count(task):
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in (?:the text|it)\s*:\s*["\'](.*?)["\']', task, re.S)
    if m:
        letter, text = m.group(1), m.group(2)
        return str(text.count(letter))
    return None


def heuristic(task):
    for h in (h_reverse_words, h_letter_count, h_arith, h_base,
              h_caesar, h_legs, h_dice):
        try:
            r = h(task)
            if r is not None: return r
        except Exception:
            continue
    return None


# ---------------- model-driven solving ----------------

CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly as it should be written), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code any data from the task into the program.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines: return None
    ans = lines[-1]
    return ans.strip("\"'")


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
