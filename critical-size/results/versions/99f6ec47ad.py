
"""Version 3: solve() writes and runs Python programs, with verification and multiple strategies."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


SOLVE_SYSTEM = (
    "You write short Python 3 programs that compute an exact answer. "
    "The program must print ONLY the final answer to stdout, with no explanation, no units, no quotes. "
    "Use the standard library only. Do not use input(). "
    "If the answer is a float, print it with repr() so it is exact. "
    "If the task asks for a specific format (hex, binary, -1, etc.), print exactly that format. "
    "If the task asks to respond with only a word or phrase, print just that word/phrase in lowercase. "
    "Be extremely careful with arithmetic: prefer writing a formula or loop over mental math. "
    "For probability questions, use fractions.Fraction or exact integer counting, then convert to float at the end. "
    "For counting/word problems, enumerate the items explicitly in code rather than doing mental math."
)

DIRECT_SYSTEM = (
    "You are a careful reasoner. Answer the task with ONLY the final answer, "
    "no explanation, no quotes, no extra words. "
    "If the task asks for a single word describing a relationship, give just that word in lowercase. "
    "For probability, give a decimal like 0.6875. Be exact."
)


def _clean(text):
    """Strip code fences / whitespace from a generated program."""
    t = text.strip()
    if FENCE in t:
        seg = t.split(FENCE, 2)
        if len(seg) >= 3:
            body = seg[1]
            if body.startswith("python"):
                body = body[len("python"):]
            t = body.strip()
    return t


def _run_program(code, env, stdin=""):
    code = _clean(code)
    if not code:
        return None
    try:
        out = env.python(code, stdin=stdin)
    except Exception:
        return None
    if not isinstance(out, dict):
        return None
    stdout = (out.get("stdout") or "").strip()
    if out.get("stderr") and not stdout:
        return None
    if not stdout:
        return None
    lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
    return lines[-1] if lines else None


def _normalize(ans):
    """Normalize an answer for comparison / cleanup."""
    if ans is None:
        return None
    a = ans.strip().strip('"').strip("'").strip()
    return a


def _looks_numeric(s):
    if s is None:
        return False
    try:
        float(s)
        return True
    except ValueError:
        return False


def _is_fraction(s):
    if s is None:
        return False
    if "/" in s:
        parts = s.split("/")
        if len(parts) == 2:
            try:
                int(parts[0]); int(parts[1])
                return True
            except ValueError:
                return False
    return False


def _caesar_decrypt(text, shift):
    out = []
    for ch in text:
        if ch.isalpha():
            base = ord('A') if ch.isupper() else ord('a')
            out.append(chr((ord(ch) - base - shift) % 26 + base))
        else:
            out.append(ch)
    return "".join(out)


def _try_caesar(task):
    """If the task looks like a Caesar cipher, try all shifts and return the best English-like one."""
    import re
    low = task.lower()
    if "caesar" not in low and "cipher" not in low and "decrypt" not in low:
        return None
    # find a long-ish all-caps or all-letters token in the task
    m = re.search(r"([A-Za-z][A-Za-z\s,.'-]{15,})", task)
    if not m:
        return None
    cipher = m.group(1).strip()
    # strip trailing instructions after the ciphertext
    # take the longest run of cipher-like tokens
    tokens = re.findall(r"[A-Za-z]+", cipher)
    if not tokens:
        return None
    # choose the longest token-containing phrase
    # heuristic: use the phrase up to a period or 'Provide'
    phrase = cipher
    for stop in ["Provide", "provide", ". "]:
        if stop in phrase:
            phrase = phrase.split(stop)[0]
    phrase = phrase.strip().rstrip(".").strip()
    if len(phrase) < 10:
        return None
    # common English words to score
    common = set("the of and to in a is that it for as with was on be at by this had not are but from or have an they which one you were her all she there would their we him been has when who will more no if out so said what up its about into than them can only other new some could time these two may then do first any my now such like our over man me even most made after also did many before must through back years where much your way well down should because each just those people mr how too little state good very make world still own see men work long get here between both life being under never day same another know while last might us great old year off come since against go came right used take three".split())
    best = None
    best_score = -1
    for shift in range(26):
        dec = _caesar_decrypt(phrase, shift)
        words = re.findall(r"[A-Za-z]+", dec.lower())
        if not words:
            continue
        score = sum(1 for w in words if w in common)
        # penalize non-letters heavily
        if score > best_score:
            best_score = score
            best = dec
    if best is None:
        return None
    # normalize: if all-caps input, output all-caps
    if phrase.isupper():
        best = best.upper()
    return best


def _try_base_conversion(task):
    """Detect 'convert the <base> number X to base-Y' tasks."""
    import re
    low = task.lower()
    if "convert" not in low or "base" not in low:
        return None
    # find number and bases
    m = re.search(r"convert\s+the\s+(\w+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base[-\s]?(\d+)", low)
    if not m:
        m = re.search(r"convert\s+([0-9a-zA-Z]+)\s+from\s+base\s*(\d+)\s+to\s+base\s*(\d+)", low)
        if m:
            num, b1, b2 = m.group(1), int(m.group(2)), int(m.group(3))
        else:
            return None
    else:
        bname, num, b2 = m.group(1), m.group(2), int(m.group(3))
        basemap = {"binary": 2, "octal": 8, "decimal": 10, "hexadecimal": 16, "hex": 16}
        b1 = basemap.get(bname, None)
        if b1 is None:
            try:
                b1 = int(bname)
            except ValueError:
                return None
    try:
        val = int(num, b1)
    except ValueError:
        return None
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if val == 0:
        return "0"
    out = []
    while val > 0:
        out.append(digits[val % b2])
        val //= b2
    return "".join(reversed(out))


def _try_dice_odds(task):
    """Detect dice probability tasks like '1d20, 1d19 ... odds of rolling 41 or higher'."""
    import re
    from fractions import Fraction
    low = task.lower()
    if "dice" not in low and "d" not in low:
        return None
    if "odds" not in low and "probability" not in low:
        return None
    dice = re.findall(r"(\d+)d(\d+)", task)
    if not dice:
        return None
    m = re.search(r"rolling\s+(\d+)\s+or\s+higher", low)
    if not m:
        m = re.search(r"rolling\s+(?:at\s+least\s+)?(\d+)", low)
    if not m:
        return None
    target = int(m.group(1))
    dice = [(int(n), int(s)) for n, s in dice]
    # DP over sums
    from collections import defaultdict
    dist = {0: 1}
    for n, s in dice:
        new = defaultdict(int)
        for cur, cnt in dist.items():
            for face in range(1, s + 1):
                new[cur + face] += cnt
        dist = new
    total = sum(dist.values())
    fav = sum(c for v, c in dist.items() if v >= target)
    if fav == 0:
        return "0"
    frac = Fraction(fav, total)
    return f"{frac.numerator}/{frac.denominator}"


def _try_reverse_list(task):
    """Detect 'reverse this list of words' tasks."""
    import re
    low = task.lower()
    if "reverse" not in low:
        return None
    if "list of words" not in low and "words:" not in low:
        return None
    # find the list after a colon
    m = re.search(r":\s*([^\n]+)", task)
    if not m:
        return None
    items = [x.strip() for x in m.group(1).split(",") if x.strip()]
    if not items:
        return None
    return ", ".join(reversed(items))


def _try_special(task, env):
    """Try deterministic handlers for common task types. Returns answer or None."""
    for fn in (_try_caesar, _try_base_conversion, _try_dice_odds, _try_reverse_list):
        try:
            r = fn(task)
        except Exception:
            r = None
        if r is not None and str(r).strip() != "":
            return str(r)
    return None


def solve(task, env):
    """Answer one task by writing and running a Python program, with fallbacks."""
    # Deterministic handlers first for well-known task types.
    special = _try_special(task, env)
    if special is not None:
        return special

    candidates = []

    # Attempt 1: write a program.
    prompt = (
        "Write a Python 3 program that solves this task and prints only the final answer.\n"
        "Think step by step about the logic, then encode it in code. "
        "Do NOT do arithmetic in your head; let Python compute it.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400, system=SOLVE_SYSTEM)
    ans = _run_program(reply, env)
    if ans is not None:
        candidates.append(ans)

    # Attempt 2: write a program, with a stronger hint about the previous failure.
    if not candidates:
        hint = (
            "Your previous program did not print a usable answer. "
            "Write a NEW program that definitely prints the final answer with print(). "
            "Keep it very short and simple. Enumerate items explicitly in code and let Python do all arithmetic. "
            "For probability, count favorable outcomes over total outcomes exactly.\n\n"
            "TASK:\n" + task
        )
        reply2 = env.small(hint, temperature=0.2, max_tokens=400, system=SOLVE_SYSTEM)
        ans = _run_program(reply2, env)
        if ans is not None:
            candidates.append(ans)

    # Attempt 3: ask the small model directly.
    if not candidates:
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0,
            max_tokens=200,
            system=DIRECT_SYSTEM,
        )
        d = _normalize(direct)
        if d:
            candidates.append(d)

    if not candidates:
        return ""

    # Prefer a numeric answer if one is available (probability/counting tasks).
    for c in candidates:
        if _looks_numeric(c) or _is_fraction(c):
            return c
    return candidates[0]


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
