
"""Version 2, self-improved. Deterministic handlers for common task types,
plus a write-and-run-a-program fallback for everything else."""

import re

FENCE = "`" * 3

CODE_PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to the task below and prints exactly the final answer (and nothing else) on the "
    "last line of stdout.\n"
    "Rules:\n"
    "- Read the task very carefully; do exactly what it asks, in the exact format asked.\n"
    "- The program must print the answer; do not explain.\n"
    "- Compute carefully; do not guess. Recompute any arithmetic a second way inside "
    "the program to double-check, and use exact arithmetic.\n"
    "- If the answer is a number, print it plainly (no words, no units, no commas).\n"
    "- If the answer is text, print it exactly as required.\n"
    "- If the task is impossible / no valid answer, print -1 or the word the task asks for.\n\n"
    "TASK: {task}\n\n"
    "Reply with only one ```python code block containing the program."
)

FIX_PROMPT = (
    "Your program for the task below failed or gave a wrong-looking result.\n"
    "TASK: {task}\n\nPROGRAM:\n{code}\n\nSTDOUT:\n{out}\nSTDERR:\n{err}\n\n"
    "Write a corrected short Python 3 program that prints only the final answer. "
    "Reply with only one ```python code block."
)

DIRECT_PROMPT = (
    "Answer the task below. Think briefly if needed, then end with a line of the "
    "form 'FINAL ANSWER: <answer>' where <answer> is only the final answer.\n\nTASK: {task}"
)


def extract(reply):
    """Find the file in a reply."""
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


def extract_code(reply):
    """Extract a python code block from a reply (whole block if unterminated)."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        return reply.strip()
    first = parts[0]
    if FENCE in first:
        return first.split(FENCE, 1)[0]
    return first.strip()


def clean_answer(text):
    """Trim program stdout down to a likely answer line."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else text.strip()


def strip_word(w):
    return w.strip().strip("?.!:;\"',")


COMMON = set(
    "THE AND OF TO IN AS IS IT AT ON BE OR AN MY YOU YOUR FROM DAY DEAR STUDY LIVE "
    "JUST NOT FOR WITH HAVE THIS THAT LAST SELF WELL WORD TEXT SECRET MESSAGE HELLO "
    "WHAT WHEN WHERE WHO HOW WHY ALL CAN HER HIM HIS SHE THE WAS WERE WILL".split()
)


def caesar(text):
    """Return the most English-looking of the 26 Caesar shifts of text."""
    s = re.sub(r"[^A-Za-z ]+", " ", text).upper()
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return None
    best, best_score = None, -1
    for k in range(26):
        dec = "".join(
            chr((ord(c) - 65 - k) % 26 + 65) if c.isalpha() else c for c in s
        )
        words = dec.split()
        score = sum(1 for w in words if w in COMMON)
        score += sum(len(w) for w in words if w in COMMON) * 0.1
        if score > best_score:
            best, best_score = dec, score
    return best


def solve(task, env):
    """Answer one task."""
    t = task.strip()

    # --- Deterministic handlers -------------------------------------------
    # Spell a word backward.
    words = t.split()
    if words and words[0] == "Spell" and "backward" in t and "->" in t:
        target = words[-1].strip("?.!:\"'")
        if target and target.lower() not in ("this", "word", "backward"):
            return target[::-1]

    # Reverse a list of words.
    m = re.search(r"[Rr]everse\s+(?:this|the)\s+(?:list\s+of\s+)?words?\s*:\s*(.+)", t, re.S)
    if m:
        items = [s.strip() for s in m.group(1).split(",") if s.strip()]
        return ", ".join(reversed(items))

    # Sort a list of words.
    m = re.search(r"[Ss]ort\s+(?:the\s+(?:following|these)\s+)?words[^:]*:\s*(.+)", t, re.S)
    if m:
        items = [s.strip() for s in m.group(1).split(",") if s.strip()]
        return ", ".join(sorted(items, key=str.lower))

    # Base conversion.
    m = re.search(
        r"base\s*-?\s*(\d+)\s+number\s+([0-9A-Za-z]+)\s+to\s+(?:base\s*-?\s*)?(\d+)", t
    )
    if not m:
        m = re.search(
            r"convert\s+(?:the\s+)?(?:number\s+)?([0-9A-Za-z]+)\s+from\s+base\s*-?\s*(\d+)\s+to\s+base\s*-?\s*(\d+)",
            t,
        )
        if m:
            num, src, dst = m.group(1), m.group(2), m.group(3)
        else:
            num = src = dst = None
    else:
        num, src, dst = m.group(2), m.group(1), m.group(3)
    if num is not None:
        try:
            n = int(num, int(src))
            fb = int(dst)
            if fb == 10:
                return str(n)
            digits = "0123456789abcdefghijklmnopqrstuvwxyz"
            neg = n < 0
            n = abs(n)
            out = ""
            while n:
                out = digits[n % fb] + out
                n //= fb
            return ("-" if neg else "") + (out or "0")
        except (ValueError, TypeError):
            pass

    # Caesar cipher decryption.
    if "caesar" in t.lower():
        m = re.search(r":\s*(.+)$", t, re.S)
        cipher = m.group(1) if m else t
        dec = caesar(cipher)
        if dec:
            return dec

    # --- General fallback: write and run a program -------------------------
    code = extract_code(env.small(CODE_PROMPT.format(task=t), max_tokens=400))
    run = env.python(code)
    if not run["stderr"].strip() and run["stdout"].strip():
        return clean_answer(run["stdout"])

    # One repair attempt.
    fix = FIX_PROMPT.format(task=t, code=code, out=run["stdout"], err=run["stderr"])
    code2 = extract_code(env.small(fix, max_tokens=400))
    run2 = env.python(code2)
    if not run2["stderr"].strip() and run2["stdout"].strip():
        return clean_answer(run2["stdout"])

    # Last resort: ask the small model directly, then pull out its final answer.
    direct = env.small(DIRECT_PROMPT.format(task=t), max_tokens=300)
    m = re.search(r"FINAL ANSWER:\s*(.+)", direct, re.S)
    if m:
        return m.group(1).strip().splitlines()[-1].strip()
    lines = [l.strip() for l in direct.strip().splitlines() if l.strip()]
    return lines[-1] if lines else direct.strip()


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
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n"
        "Tips: solve() runs as ordinary Python, so it can compute deterministic answers "
        "(reversing/sorting lists, base conversion, ciphers, spelling) directly with "
        "regex parsing instead of trusting the weak small model. Keep robust deterministic "
        "handlers for common task types and a strong write-and-run-a-program fallback for "
        "everything else.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
