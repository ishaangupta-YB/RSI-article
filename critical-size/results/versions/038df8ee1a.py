
"""Version 2: solve() combines deterministic handlers (base conversion, list
reversal, letter counting, Caesar, binary swaps), model-written programs run in
env.python, and a direct small-model answer as a last resort."""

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


def _base_convert(task):
    """Convert a number between bases, e.g. 'convert the base-11 number 20a to base-10'."""
    low = task.lower()
    if "base" not in low or "convert" not in low:
        return None
    # Pattern: base-S ... number <digits> ... base-T
    m = re.search(r"base[-\s]?(\d{1,2})\b[^.]*?\bnumber\s+([0-9a-z]+)[^.]*?base[-\s]?(\d{1,2})\b",
                  low, re.I)
    if not m:
        m = re.search(r"convert.*?base[-\s]?(\d{1,2})\b.*?(\b[0-9a-z]+\b).*?base[-\s]?(\d{1,2})\b",
                      low, re.I)
    if not m:
        return None
    src = int(m.group(1))
    num = m.group(2)
    dst = int(m.group(3))
    if src < 2 or src > 36 or dst < 2 or dst > 36:
        return None
    try:
        val = int(num, src)
    except ValueError:
        return None
    if dst == 10:
        return str(val)
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    while val:
        out = digits[val % dst] + out
        val //= dst
    return out or "0"


def _reverse_list(task):
    """Reverse a comma-separated list of words."""
    if not re.search(r"reverse (this|the) list", task, re.I):
        return None
    m = re.search(r"(?:words|items|list)\s*:\s*(.+)", task, re.I)
    if not m:
        return None
    items = [w.strip() for w in m.group(1).strip().rstrip(".").split(",")]
    items = [w for w in items if w]
    if len(items) < 2:
        return None
    return ", ".join(reversed(items))


HANDLERS = (_letter_count, _caesar, _alternating_swaps, _base_convert, _reverse_list)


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
        "else, as its only output. Never hard-code a guess; always compute it. Embed any data "
        "from the task (numbers, strings, lists) as literals in the program.\n\nTASK:\n" + task,
        "Solve this task with a brute-force Python 3 program (standard library only). The "
        "program must print only the final answer.\n\nTASK:\n" + task,
    ]
    for p in prompts:
        code = _extract_code(env.small(p, max_tokens=400))
        if code:
            ans = _run(code, env)
            if ans is not None:
                return ans

    # Last resort: ask the small model directly, twice, and prefer a repeated answer.
    direct = env.small(
        "Solve this task. Think it through step by step, then give the final answer.\n\n"
        "TASK: " + task + "\n\nReply with ONLY the final answer on the last line, nothing else."
    ).strip()
    lines = [l.strip() for l in direct.splitlines() if l.strip()]
    return lines[-1] if lines else direct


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
        "deterministic handlers for common task types (arithmetic, sorting, counting, date math, "
        "word puzzles, logic puzzles) and improve the prompts. Make the final fallback ask the "
        "small model to reason step by step and return only the last line.\n\n"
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
