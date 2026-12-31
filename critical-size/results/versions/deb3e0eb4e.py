
"""Version 2: adds deterministic handlers for base conversion, word-list reversal,
and family relationships; improves the program-writing prompts for arithmetic."""

import re

FENCE = "`" * 3

# Words used to score Caesar shifts (common English words + a few document words).
COMMON_WORDS = set("""the of and to in a is that it for was on are as with his they be at one
have not this but we you he she all can her had who its were from has or an my me him them no
so if do about out which their there when what would each people get been make like time very
over even most our still because into through back after where does man just now before any
too same work life year years day days way world own know think first last good great new old
long little other right left big small high low use may him two how then than these those
project gutenberg archive foundation compilation copyright collection electronic works
literary upon said every without within shall under never also""".split())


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


def _to_base(n, b):
    if n == 0:
        return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(digits[n % b])
        n //= b
    return ("-" if neg else "") + "".join(reversed(out))


_BASE_NAMES = {"binary": 2, "decimal": 10, "octal": 8, "hexadecimal": 16, "hex": 16}


def _base_convert(task):
    """Convert a number between bases, e.g. 'convert the base-4 number 21331 to binary'."""
    low = task.lower()
    if "base" not in low and "binary" not in low and "decimal" not in low:
        return None
    m = (re.search(r"base[- ](\d+)\s*number\s+([0-9a-z]+)\s+to\s+(?:base[- ](\d+)|(\w+))", low)
         or re.search(r"convert\s+([0-9a-z]+)\s+from\s+base[- ](\d+)\s+to\s+(?:base[- ](\d+)|(\w+))", low))
    if not m:
        return None
    groups = m.groups()
    if len(groups) == 4 and groups[1] is not None and groups[0].isdigit() is False or True:
        pass
    # Normalise the two possible match shapes.
    try:
        if groups[0].isdigit():
            src_base, src_num, dst = int(groups[0]), groups[1], groups[2] or groups[3]
        else:
            src_num, src_base, dst = groups[0], int(groups[1]), groups[2] or groups[3]
    except (ValueError, TypeError):
        return None
    if dst is None:
        return None
    dst = dst.lower()
    dst_base = _BASE_NAMES.get(dst)
    if dst_base is None:
        m2 = re.search(r"base[- ](\d+)", dst)
        if not m2:
            return None
        dst_base = int(m2.group(1))
    try:
        val = int(src_num, src_base)
    except ValueError:
        return None
    return _to_base(val, dst_base)


def _reverse_words(task):
    """Reverse a comma-separated list of words."""
    m = re.search(r"reverse\s+(?:this|the)\s+list\s+of\s+words\s*:\s*([^\n]+)", task, re.I)
    if not m:
        return None
    words = [w.strip() for w in m.group(1).split(",") if w.strip()]
    if not words:
        return None
    return ", ".join(reversed(words))


def _relationship(task, env):
    """'X is married to Y. How is X related to Y?' -> husband/wife via a name-gender ask."""
    low = task.lower()
    if "how is" not in low or "related to" not in low:
        return None
    q = re.search(r"how\s+is\s+([A-Za-z]+)\s+related\s+to\s+([A-Za-z]+)", low)
    if not q:
        return None
    a, b = q.group(1), q.group(2)
    # Look for a marriage statement linking a and b (in either direction).
    linked = bool(re.search(r"\b" + a + r"\s+is\s+married\s+to\s+" + b + r"\b", low)
                  or re.search(r"\b" + b + r"\s+is\s+married\s+to\s+" + a + r"\b", low))
    if not linked:
        return None
    gender = None
    try:
        gender = env.small(
            "Is the first name '" + a.capitalize() + "' most commonly a male or female name? "
            "Reply with exactly one word: male or female.", max_tokens=10).strip().lower()
    except Exception:
        gender = None
    if "female" in (gender or ""):
        return "wife"
    return "husband"


HANDLERS = (_letter_count, _caesar, _alternating_swaps, _base_convert, _reverse_words)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Handlers that need the env come first.
    for handler in (_relationship,):
        try:
            ans = handler(task, env)
        except Exception:
            ans = None
        if ans is not None:
            return ans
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
        "task below by direct computation. First, in comments, restate the quantities given in "
        "the task and the exact arithmetic or logic needed. Then compute it in Python. The "
        "program must print exactly one line: the final answer, and nothing else. Never "
        "hard-code a guess; always compute it.\n\nTASK:\n" + task,
        "Solve this task with a brute-force Python 3 program (standard library only). The "
        "program must print only the final answer.\n\nTASK:\n" + task,
    ]
    for p in prompts:
        code = _extract_code(env.small(p, max_tokens=400))
        if code:
            ans = _run(code, env)
            if ans is not None:
                return ans

    # Last resort: ask the small model directly.
    return env.small(
        task + "\n\nReply with only the final answer, nothing else. "
        "If it requires arithmetic, compute it carefully step by step before answering."
    ).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Keep the overall structure of solve(): cheap deterministic handlers first, then model-written "
        "Python programs run via env.python, then a direct small-model answer. You may add more "
        "deterministic handlers for common task types and improve the prompts.\n\n"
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
