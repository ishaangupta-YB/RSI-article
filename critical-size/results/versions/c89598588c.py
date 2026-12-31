
"""Version 2: solve() adds more deterministic handlers (animal legs, base
conversion, word-list reversal, sorting), a safer arithmetic-expression path,
and stronger program-generation prompts before falling back to the small model."""

import re

FENCE = "`" * 3

COMMON_WORDS = set("""the of and to in a is that it for was on are as with his they be at one
have not this but we you he she all can her had who its were from has or an my me him them no
so if do about out which their there when what would each people get been make like time very
over even most our still because into through back after where does man just now before any
too same work life year years day days way world own know think first last good great new old
long little other right left big small high low use may two how then than these those
project gutenberg archive foundation compilation copyright collection electronic works
literary upon said every without within shall under never also""".split())

# Legs per animal for the "how many legs" family of tasks.
ANIMAL_LEGS = {
    "spider": 8, "spiders": 8, "octopus": 8, "octopuses": 8, "octopi": 8,
    "crab": 8, "crabs": 8, "scorpion": 8, "scorpions": 8,
    "beetle": 6, "beetles": 6, "insect": 6, "insects": 6, "ant": 6, "ants": 6,
    "bee": 6, "bees": 6, "fly": 6, "flies": 6, "butterfly": 6, "butterflies": 6,
    "dragonfly": 6, "grasshopper": 6, "cockroach": 6, "mosquito": 6,
    "centipede": 100, "millipede": 400,
    "lion": 4, "lions": 4, "dog": 4, "dogs": 4, "cat": 4, "cats": 4,
    "horse": 4, "horses": 4, "cow": 4, "cows": 4, "cattle": 4,
    "elephant": 4, "elephants": 4, "tiger": 4, "tigers": 4, "bear": 4, "bears": 4,
    "wolf": 4, "wolves": 4, "fox": 4, "foxes": 4, "deer": 4, "mouse": 4,
    "mice": 4, "rabbit": 4, "rabbits": 4, "sheep": 4, "goat": 4, "goats": 4,
    "pig": 4, "pigs": 4, "zebra": 4, "giraffe": 4, "camel": 4, "donkey": 4,
    "chicken": 2, "chickens": 2, "bird": 2, "birds": 2, "duck": 2, "ducks": 2,
    "human": 2, "humans": 2, "person": 2, "people": 2, "child": 2, "children": 2,
    "penguin": 2, "penguins": 2, "ostrich": 2, "ostriches": 2,
    "fish": 0, "fishes": 0, "snake": 0, "snakes": 0, "worm": 0, "worms": 0,
}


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


def _code_blocks(reply):
    blocks = []
    if "```" in reply:
        parts = reply.split("```")
        for i in range(len(parts)):
            if i % 2 == 1:
                b = parts[i].strip()
                if b[:6].lower() == "python":
                    b = b[6:]
                blocks.append(b.strip())
    else:
        blocks.append(reply)
    return blocks


def _extract_code(reply):
    """Pull a runnable program (one that prints something) out of a model reply."""
    for b in _code_blocks(reply):
        if "print" not in b:
            continue
        try:
            compile(b, "gen.py", "exec")
        except Exception:
            continue
        return b
    return None


def _run(code, env):
    """Run generated code, return the last non-empty stdout line, or None."""
    try:
        r = env.python(code)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    if not out or r.get("stderr"):
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else None


def _run_expr(expr, env):
    """Safely evaluate a pure-Python arithmetic expression via env.python."""
    if not re.fullmatch(r"[0-9a-zA-Z_\+\-\*/%\(\)\.\,\s^]+", expr or ""):
        return None
    code = "print(" + expr + ")"
    return _run(code, env)


def _letter_count(task):
    """Count occurrences of a quoted letter inside a quoted text."""
    low = task.lower()
    if "how many" not in low or "letter" not in low:
        return None
    m = re.search(r'letter\s+"([^"])"', task, re.I) or re.search(r"letter\s+'([^'])'", task, re.I)
    if not m:
        return None
    texts = re.findall(r'"([^"]+)"', task)
    if len(texts) < 2:
        return None
    return str(texts[-1].count(m.group(1)))


def _caesar(task):
    """Brute-force all 26 Caesar shifts, score by common words, return best plaintext."""
    if "caesar" not in task.lower():
        return None
    m = re.search(r"(?:text|cipher|message)\s*:\s*(.+)", task, re.I)
    if not m:
        return None
    cipher = re.split(r"\n|Provide|Please|Respond", m.group(1), flags=re.I)[0].strip()
    if not re.search(r"[A-Za-z]{3}", cipher):
        return None
    best, best_score = None, -1
    for shift in range(26):
        dec = []
        for c in cipher:
            if c.isalpha():
                base = ord("a") if c.islower() else ord("A")
                dec.append(chr((ord(c) - base - shift) % 26 + base))
            else:
                dec.append(c)
        dec = "".join(dec)
        score = sum(w.lower() in COMMON_WORDS for w in re.findall(r"[A-Za-z]+", dec))
        if score > best_score:
            best_score, best = score, dec
    return best


def _alternating_swaps(task):
    """Minimum swaps (any two positions) to make a binary string alternating."""
    m = re.search(r"alternating\s*:\s*([01]+)", task, re.I)
    if not m:
        runs = re.findall(r"[01]{8,}", task)
        if not runs:
            return None
        s = runs[-1]
    else:
        s = m.group(1)
    n = len(s)
    ones = s.count("1")
    zeros = n - ones
    candidates = []
    for p in ("01", "10"):
        pattern = (p * (n // 2 + 1))[:n]
        if pattern.count("1") == ones and pattern.count("0") == zeros:
            candidates.append(pattern)
    if not candidates:
        return "-1"
    mism = min(sum(a != b for a, b in zip(s, pat)) for pat in candidates)
    return str(mism // 2)


def _legs(task):
    """Total legs for a list of counts of animals."""
    if not re.search(r"how many legs", task, re.I):
        return None
    pairs = re.findall(r"(\d+)\s+([a-zA-Z]+(?:\s+[a-zA-Z]+)?)", task)
    if not pairs:
        return None
    total = 0
    used = False
    for count, name in pairs:
        name = name.strip().lower()
        if name in ANIMAL_LEGS:
            total += int(count) * ANIMAL_LEGS[name]
            used = True
        elif name.rstrip("s") in ANIMAL_LEGS:
            total += int(count) * ANIMAL_LEGS[name.rstrip("s")]
            used = True
    if not used:
        return None
    return str(total)


def _base_convert(task):
    """Convert a number between bases."""
    if not re.search(r"base", task, re.I):
        return None
    m = (re.search(r"base[- ]?(\d+)\s*number\s+([0-9a-z]+)\s*(?:number\s*)?to\s*(?:base[- ]?(\d+))?", task, re.I)
         or re.search(r"convert\s+(?:the\s+)?base[- ]?(\d+)\s+number\s+([0-9a-z]+)\s+to\s+base[- ]?(\d+)", task, re.I))
    if not m:
        return None
    src, num, dst = int(m.group(1)), m.group(2).strip(), m.group(3)
    if not dst:
        return None
    dst = int(dst)
    try:
        val = int(num, src)
    except ValueError:
        return None
    if dst < 2 or dst > 36 or src < 2 or src > 36:
        return None
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if val == 0:
        return "0"
    out = []
    while val:
        out.append(digits[val % dst])
        val //= dst
    return "".join(reversed(out))


def _reverse_words(task):
    """Reverse a comma-separated list of words."""
    m = re.search(r"[Rr]everse (?:this |the )?list of words[:\s]+(.+)", task)
    if not m:
        return None
    words = [w.strip() for w in m.group(1).split(",") if w.strip()]
    if len(words) < 2:
        return None
    return ", ".join(reversed(words))


def _sort_words(task):
    """Sort a comma-separated list of words alphabetically."""
    m = re.search(r"[Ss]ort (?:this |the )?list of words[:\s]+(.+)", task)
    if not m:
        return None
    words = [w.strip() for w in m.group(1).split(",") if w.strip()]
    if len(words) < 2:
        return None
    return ", ".join(sorted(words))


def _simple_arith(task):
    """Direct arithmetic like 'What is 17 * 23?' or '12 + 5'."""
    m = re.search(r"(-?[\d,\.]+)\s*(\+|\-|\*|x|×|/|÷|\^|\*\*)\s*(-?[\d,\.]+)", task.replace(",", ""))
    if not m:
        return None
    a, op, b = m.group(1), m.group(2), m.group(3)
    try:
        a, b = float(a), float(b)
    except ValueError:
        return None
    if op in ("+",):
        r = a + b
    elif op in ("-",):
        r = a - b
    elif op in ("*", "x", "×"):
        r = a * b
    elif op in ("/", "÷"):
        if b == 0:
            return None
        r = a / b
        if r == int(r):
            return str(int(r))
        return str(r)
    elif op in ("^", "**"):
        r = a ** b
    else:
        return None
    if r == int(r):
        return str(int(r))
    return str(r)


HANDLERS = (_letter_count, _caesar, _alternating_swaps, _legs, _base_convert,
            _reverse_words, _sort_words, _simple_arith)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for handler in HANDLERS:
        try:
            ans = handler(task)
        except Exception:
            ans = None
        if ans is not None:
            return ans

    # Prefer real computation: have the small model write a program, then run it.
    prompts = [
        "Write a complete Python 3 program (standard library only, no input) that solves the "
        "task below by direct computation and prints exactly the final answer, and nothing "
        "else, as its only output. Never hard-code a guess; always compute it. Do not print "
        "any explanation, units, or extra words - only the answer value.\n\nTASK:\n" + task,
        "Solve this task with a brute-force Python 3 program (standard library only). The "
        "program must print only the final answer, with no other text.\n\nTASK:\n" + task,
    ]
    for p in prompts:
        code = _extract_code(env.small(p, max_tokens=400))
        if code:
            ans = _run(code, env)
            if ans is not None:
                return ans

    # Arithmetic fallback: ask for one Python expression and evaluate it.
    try:
        expr = env.small(
            "The task below needs a numeric answer. Reply with ONE Python arithmetic "
            "expression (numbers and + - * / ** ( ) only, no variables, no text) that "
            "computes the final answer. If the task is not pure arithmetic, reply NONE.\n\n"
            "TASK: " + task, max_tokens=60).strip()
        if expr and expr != "NONE":
            val = _run_expr(expr.strip().strip("`").strip(), env)
            if val is not None:
                return val
    except Exception:
        pass

    # Last resort: ask the small model directly.
    return env.small(task + "\n\nReply with only the final answer, nothing else.").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Keep the overall structure of solve(): cheap deterministic handlers first, then model-written "
        "Python programs run via env.python, then an arithmetic-expression path, then a direct small-model answer. "
        "You may add more deterministic handlers for common task types and improve the prompts. "
        "The small model is unreliable at arithmetic, so prefer running code in env.python over trusting its mental math.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    for attempt in range(2):
        reply = env.big(prompt if attempt == 0 else prompt + "\n\nIMPORTANT: reply with the complete file in ONE " + FENCE + "python block, nothing else.")
        try:
            out = extract(reply)
            compile(out, "agent.py", "exec")
            if "def solve" in out and "def improve" in out:
                return out
        except Exception:
            continue
    return source
