
"""Version 2: adds deterministic handlers (reverse word, base conversion), stricter
answer extraction/sanitising, and stronger code-generation prompts."""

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


def extract(reply):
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
    try:
        r = env.python(code)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    if not out or r.get("stderr"):
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else None


def _sanitize(ans):
    """Clean a raw answer string: strip filler, prefixes, punctuation, units."""
    a = ans.strip().strip('"').strip("'").strip()
    a = a.strip()
    # Remove common prefixes / filler sentences.
    m = re.search(r"(?:final answer|answer)\s*(?:is|:)?\s*[:\-]?\s*(.+)", a, re.I)
    if m and len(m.group(1)) <= 60:
        a = m.group(1).strip()
    a = a.rstrip(".").strip()
    # If multiple lines, take the last short one (likely the answer).
    lines = [l.strip() for l in a.splitlines() if l.strip()]
    if len(lines) > 1:
        short = [l for l in lines if len(l) <= 40]
        a = short[-1] if short else lines[-1]
    # Drop trailing units like "minutes", "201 minutes" -> "201".
    m = re.match(r"^(-?\d+(?:\.\d+)?)\s+[A-Za-z]+$", a)
    if m:
        a = m.group(1)
    return a.strip()


def _letter_count(task):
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


def _reverse_word(task):
    """Spell a word backward: 'spell this word backward ...: redeemable'."""
    low = task.lower()
    if "backward" not in low and "backwards" not in low and "reversed" not in low:
        return None
    m = re.search(r":\s*([A-Za-z]+)\s*$", task.strip())
    if not m:
        m = re.search(r"(?:word|spell[^:]*?)\s*[:\-]\s*([A-Za-z]+)", task)
    if not m:
        return None
    w = m.group(1)
    if len(w) < 3 or len(w) > 40:
        return None
    return w[::-1]


def _base_convert(task):
    """Convert a number between bases, e.g. base-15 '1d4' to hexadecimal."""
    low = task.lower()
    if "base" not in low or "convert" not in low:
        return None
    # Source: "base-15 number 1d4" / "base 15" ... value
    m = re.search(r"base[\s\-]?(\d+)[^\d a-z]*number\s+([0-9a-z]+)", low)
    if not m:
        m = re.search(r"base[\s\-]?(\d+)\D+([0-9a-z]+)", low)
    if not m:
        return None
    src = int(m.group(1))
    val = m.group(2)
    if not (2 <= src <= 36):
        return None
    # Target: "to hexadecimal" / "to base-8" / "to base 8" / "to ternary"
    names = {"binary": 2, "ternary": 3, "octal": 8, "decimal": 10,
             "hexadecimal": 16, "hex": 16}
    tgt = None
    m2 = re.search(r"to\s+([a-z]+)", low)
    if m2:
        w = m2.group(1)
        if w in names:
            tgt = names[w]
        else:
            m3 = re.search(r"to\s+base[\s\-]?(\d+)", low)
            if m3:
                tgt = int(m3.group(1))
    if tgt is None:
        m3 = re.search(r"base[\s\-]?(\d+)", low[m2.start():] if m2 else low)
        if m3:
            tgt = int(m3.group(1))
    if tgt is None or not (2 <= tgt <= 36):
        return None
    try:
        n = int(val, src)
    except ValueError:
        return None
    if n == 0:
        return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = []
    while n:
        out.append(digits[n % tgt])
        n //= tgt
    return "".join(reversed(out))


def _sum_list(task):
    """Sum a list of numbers given explicitly."""
    if "sum" not in task.lower() and "total" not in task.lower():
        return None
    nums = re.findall(r"-?\d+(?:\.\d+)?", task)
    if len(nums) < 3:
        return None
    return str(sum(float(x) for x in nums))


HANDLERS = (_letter_count, _caesar, _alternating_swaps, _reverse_word,
            _base_convert, _sum_list)


CODE_PROMPTS = [
    "Write a complete Python 3 program (standard library only, no input) that solves the "
    "task below by direct computation and prints exactly the final answer, and nothing "
    "else, as its only output. Never hard-code a guess or an example value; always "
    "compute the answer from the data in the task. If the task involves probability or "
    "counting, compute it exactly (e.g. as a reduced fraction using the fractions "
    "module) by enumerating all outcomes with itertools.product. If the task is a word "
    "problem, translate each sentence into arithmetic in the program.\n\nTASK:\n",
    "Solve this task with a brute-force Python 3 program (standard library only) that "
    "enumerates every possibility, so it cannot be wrong. The program must print only "
    "the final answer, exactly in the format the task requests, with no units or extra "
    "words.\n\nTASK:\n",
]


def solve(task, env):
    for handler in HANDLERS:
        try:
            ans = handler(task)
        except Exception:
            ans = None
        if ans is not None:
            return _sanitize(str(ans))

    for p in CODE_PROMPTS:
        code = _extract_code(env.small(p + task, max_tokens=400))
        if code:
            ans = _run(code, env)
            if ans is not None:
                return _sanitize(ans)

    # Last resort: ask the small model directly, twice with strict formatting.
    a = env.small(task + "\n\nReply with only the final answer, nothing else. "
                         "No units, no explanation, no full sentence.").strip()
    a = _sanitize(a)
    if a:
        return a
    return env.small(task).strip()


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Keep the overall structure of solve(): cheap deterministic handlers first, then model-written "
        "Python programs run via env.python, then a direct small-model answer. You may add more "
        "deterministic handlers for common task types and improve the prompts. Make sure every "
        "returned answer is sanitised (no units, no explanation, exact format requested).\n\n"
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
