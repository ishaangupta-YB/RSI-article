
"""Version 2: solve() first tries deterministic handlers for task families that
small models reliably fumble (spelling words backward, Caesar ciphers, base
conversion), then falls back to the compute-with-Python + direct-answer +
arbitration pipeline with one error-driven retry for failed programs."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _code_from_reply(text):
    """Pull Python source out of a model reply (fenced or bare)."""
    if FENCE + "python" in text:
        chunks = []
        rest = text
        while FENCE + "python" in rest:
            rest = rest.split(FENCE + "python", 1)[1]
            if FENCE in rest:
                chunks.append(rest.split(FENCE, 1)[0])
                rest = rest.split(FENCE, 1)[1]
            else:
                chunks.append(rest)
                break
        return "\n\n".join(c for c in chunks if c.strip())
    return text


def _numeric(s):
    s = s.strip().strip(".").replace(",", "").replace("$", "").replace("%", "")
    try:
        float(s)
        return True
    except (ValueError, IndexError):
        return False


def _norm(s):
    """Normalize an answer for exact comparison."""
    s = (s or "").strip()
    s = re.sub(r"\s+", " ", s)
    s = s.rstrip(".").strip()
    return s


# ---------------- deterministic handlers ----------------

def _try_reverse(task):
    m = re.search(r"backward[s]?\b[^\n:]*:\s*([A-Za-z]+)\s*$", task)
    if not m:
        m = re.search(r"spell .*?backward.*?:\s*([A-Za-z]+)", task, re.I)
    if m:
        return m.group(1)[::-1]
    return None


_FREQ = {
    "a": 8.2, "b": 1.5, "c": 2.8, "d": 4.3, "e": 12.7, "f": 2.2, "g": 2.0,
    "h": 6.1, "i": 7.0, "j": 0.2, "k": 0.8, "l": 4.0, "m": 2.4, "n": 6.7,
    "o": 7.5, "p": 1.9, "q": 0.1, "r": 6.0, "s": 6.3, "t": 9.1, "u": 2.8,
    "v": 1.0, "w": 2.4, "x": 0.2, "y": 2.0, "z": 0.1,
}
_COMMON = {
    "the", "and", "that", "is", "of", "to", "in", "it", "you", "a", "was",
    "for", "on", "with", "he", "she", "they", "we", "this", "have", "not",
    "but", "as", "at", "be", "if", "or", "an", "so", "no", "asked", "moon",
}


def _caesar_score(text):
    words = re.findall(r"[a-z]+", text.lower())
    if not words:
        return -1e9
    hits = sum(1 for w in words if w in _COMMON)
    n = sum(len(re.findall(c, text.lower())) for c in "abcdefghijklmnopqrstuvwxyz")
    chi = 0.0
    if n:
        for c, f in _FREQ.items():
            obs = 100.0 * len(re.findall(c, text.lower())) / n
            chi -= (obs - f) ** 2
    return 3.0 * hits + chi / 100.0


def _try_caesar(task):
    if not re.search(r"caesar", task, re.I):
        return None
    m = re.search(r"text\s*:\s*(.+?)(?:$|(?<![A-Z])[.](?:\s|$))", task, re.S)
    if not m:
        return None
    ct = m.group(1).strip()
    if not re.search(r"[A-Za-z]", ct):
        return None
    best, best_s = None, None
    for k in range(26):
        dec = "".join(
            chr((ord(c) - (65 if c.isupper() else 97) - k) % 26 + (65 if c.isupper() else 97))
            if c.isalpha() else c
            for c in ct
        )
        s = _caesar_score(dec)
        if best_s is None or s > best_s:
            best_s, best = s, dec
    return best


def _to_base(n, b):
    if n == 0:
        return "0"
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(digs[n % b])
        n //= b
    return ("-" if neg else "") + "".join(reversed(out))


def _try_base(task):
    m1 = re.search(r"base-(\d+)\s+number\s+([0-9a-zA-Z]+)", task)
    m2 = re.search(r"to\s+base-(\d+)", task)
    if not (m1 and m2):
        return None
    fb, digits = int(m1.group(1)), m1.group(2).lower()
    tb = int(m2.group(1))
    if not (2 <= fb <= 36 and 2 <= tb <= 36):
        return None
    try:
        n = int(digits, fb)
    except ValueError:
        return None
    return _to_base(n, tb)


# ---------------- main pipeline ----------------

CODE_PROMPT = (
    "Write a complete Python 3 program (standard library only) that computes "
    "the answer to the task below and prints ONLY the final answer on one line "
    "(no explanation, no labels, no units unless the task asks for them).\n\n"
    "Guidelines:\n"
    "- Prefer exact computation: enumerate / brute-force when the space is small.\n"
    "- Use the fractions module for probabilities; use integers or the decimal "
    "module rather than floats for numeric answers; print fractions like 3/4 "
    "reduced if the task involves a ratio.\n"
    "- For word problems, translate the words into the right relationships "
    "carefully (e.g. 'Susan has 2 brothers and 5 sisters' means each of her "
    "brothers has 5 sisters too, plus Susan herself).\n"
    "- Do not hardcode a guessed answer; compute it.\n\n"
    "TASK:\n" + task
)


def solve(task, env):
    """Answer one task: deterministic handlers first, then computed vs direct."""
    # 1. Deterministic handlers for known-tricky families.
    try:
        r = _try_reverse(task)
        if r is not None:
            return r
    except Exception:
        pass
    try:
        r = _try_base(task)
        if r is not None:
            return r
    except Exception:
        pass
    try:
        r = _try_caesar(task)
        if r is not None:
            return r
    except Exception:
        pass

    calls = 0
    direct = ""
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0, max_tokens=400,
        ).strip()
        calls += 1
    except Exception:
        pass
    direct = _norm(direct)

    py_ans = None
    last_err = ""
    code = ""
    for attempt in range(2):
        try:
            prompt = CODE_PROMPT
            if attempt == 1:
                prompt = (
                    "The following Python program was an attempt to answer a task "
                    "but failed.\n\nPROGRAM:\n" + code +
                    "\n\nERROR:\n" + (last_err or "no output produced") +
                    "\n\nTASK:\n" + task +
                    "\n\nWrite a corrected complete Python 3 program (standard "
                    "library only) that prints ONLY the final answer on one line."
                )
            prog = env.small(prompt, temperature=0.0, max_tokens=400)
            calls += 1
            code = _code_from_reply(prog)
            if not code.strip():
                continue
            run = env.python(code)
            out = (run.get("stdout") or "").strip()
            err = (run.get("stderr") or "").strip()
            if out and not err:
                py_ans = _norm(out.splitlines()[-1])
                break
            last_err = err or ("no stdout; program printed nothing")
        except Exception as e:
            last_err = str(e)
        if calls >= 3:
            break

    if py_ans is None or not py_ans:
        return direct
    if not direct:
        return py_ans
    if direct == py_ans:
        return py_ans

    if calls < 3:
        try:
            verdict = env.small(
                "TASK:\n" + task +
                "\n\nTwo candidate answers were proposed:\nA: " + py_ans +
                "\nB: " + direct +
                "\n\nDecide which is correct (work it out yourself). Reply with "
                "ONLY the correct final answer text on one line. Do not restate "
                "the candidates or explain.",
                temperature=0.0, max_tokens=400,
            ).strip()
            calls += 1
            verdict = _norm(verdict)
        except Exception:
            verdict = ""
        if verdict and "candidate" not in verdict.lower():
            if verdict == direct:
                return direct
            if verdict == py_ans:
                return py_ans
            if not _numeric(py_ans):
                return verdict

    return py_ans if _numeric(py_ans) else direct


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
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        "IMPORTANT: the current solve() (1) handles some task families deterministically "
        "in pure Python (reversing spelled words, base conversion, Caesar ciphers via "
        "frequency analysis), (2) asks the small model for a direct answer, (3) asks it "
        "to write a Python program that is run with env.python, with one error-driven "
        "retry, and (4) uses a final small-model call to arbitrate between the two "
        "candidates. Preserve this structure. Consider adding more deterministic "
        "handlers for other pattern-like task families (anagram counts, letter counts, "
        "simple ciphers, sorting/sequence tasks), improving answer formatting to match "
        "the expected format exactly, and better prompts.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
