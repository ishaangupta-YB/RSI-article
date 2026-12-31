
"""Version 3: adds deterministic code handlers (run directly by env.python, no
small-model call) for task families that are easy to parse but that the model
kept fumbling: word reversal, Caesar decryption, base conversion, and dice
probability. Everything else still goes through the generate-a-program path
with richer strategy hints (probability via itertools.product + Fraction,
"print ONLY the answer"), one error-fed-back retry, then a direct fallback.
Arithmetic is always done by the interpreter, never the model."""

import re


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    fence = "`" * 3
    parts = reply.split(fence + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(fence + "python").join(parts).rsplit(fence, 1)[0]] + [
        p.split(fence, 1)[0] for p in parts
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
    """Pull a runnable Python program out of a model reply."""
    fence = "`" * 3
    if fence in reply:
        parts = reply.split(fence)
        for i in range(1, len(parts), 2):
            b = parts[i]
            if b.startswith("python"):
                b = b[len("python"):]
            b = b.strip("\n").strip()
            try:
                compile(b, "prog.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    r = reply.strip()
    if r.startswith(fence):
        r = r.lstrip(fence)
        if r.startswith("python"):
            r = r[len("python"):]
        r = r.rsplit(fence, 1)[0]
    try:
        compile(r, "prog.py", "exec")
        return r
    except (SyntaxError, ValueError):
        return None


def _py(env, code):
    """Run a snippet, return its last stdout line or None."""
    try:
        r = env.python(code)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    if (r.get("stderr") or "").strip():
        return None
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return lines[-1] if lines else None


BASE_NAMES = {
    "binary": 2, "ternary": 3, "quaternary": 4, "quinary": 5, "senary": 6,
    "septenary": 7, "octal": 8, "octenary": 8, "nonary": 9, "decimal": 10,
    "undenary": 11, "duodecimal": 12, "tridecimal": 13, "hexadecimal": 16,
    "vigesimal": 20,
}
WORD_NUM = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20,
}


def _base_number(task):
    """Return (digits, source_base) from phrases like 'the binary number 1101'."""
    m = re.search(r"(?:the\s+)?([a-z]+)[-\s]base\s*(?:number)?\s+([0-9a-f]+)", task)
    if m and m.group(1) in BASE_NAMES:
        return m.group(2), BASE_NAMES[m.group(1)]
    m = re.search(r"base[-\s]?(\d+)\s+number\s+([0-9a-f]+)", task)
    if m:
        return m.group(2), int(m.group(1))
    m = re.search(r"(?:the\s+)?(binary|ternary|quaternary|quinary|senary|septenary|octal|nonary|decimal|duodecimal|hexadecimal|vigesimal)\s+number\s+([0-9a-f]+)", task)
    if m:
        return m.group(2), BASE_NAMES[m.group(1)]
    return None, None


def _target_base(task):
    m = re.search(r"to\s+(?:base[-\s]?(\d+)|base\s+([a-z]+))", task)
    if not m:
        return None
    if m.group(1):
        return int(m.group(1))
    w = m.group(2)
    if w in WORD_NUM:
        return WORD_NUM[w]
    if w in BASE_NAMES:
        return BASE_NAMES[w]
    return None


def direct_solve(task, env):
    """Deterministic handlers for well-known task shapes. Return answer or None."""
    t = task.lower()

    # 1. Reverse a word.
    m = re.search(r"spell (?:this|the) word backward[^:]*:\s*([a-z]+)", t)
    if m:
        return _py(env, "print(%r[::-1])" % m.group(1))

    # 2. Caesar cipher: brute-force all 26 shifts, pick most English-like.
    m = re.search(r"caesar cipher text:\s*(.+)", task, re.I)
    if m:
        ct = m.group(1).strip().rstrip(".?! ")
        code = (
            "ct = %r\n"
            "def sh(c,k):\n"
            "    if c.isupper(): return chr((ord(c)-65+k)%%26+65)\n"
            "    if c.islower(): return chr((ord(c)-97+k)%%26+97)\n"
            "    return c\n"
            "words=['the','and','ing','ion','tio','ent','ati','for','her','ter',"
            "'hat','tha','ere','ate','his','con','ver','all','men','ted','ith']\n"
            "best=None;bs=-1\n"
            "for k in range(26):\n"
            "    s=''.join(sh(c,k) for c in ct)\n"
            "    sc=sum(s.lower().count(w) for w in words)\n"
            "    if sc>bs: bs=sc;best=s\n"
            "print(best.strip())\n" % ct
        )
        return _py(env, code)

    # 3. Base conversion.
    digits, sb = _base_number(task)
    tb = _target_base(task)
    if digits is not None and tb:
        code = (
            "n = int(%r, %d)\n"
            "b = %d\n"
            "d = '0123456789abcdefghijklmnopqrstuvwxyz'\n"
            "if n == 0:\n"
            "    r = '0'\n"
            "else:\n"
            "    r = ''\n"
            "    while n:\n"
            "        r = d[n %% b] + r\n"
            "        n //= b\n"
            "print(r)\n" % (digits, sb, tb)
        )
        return _py(env, code)

    # 4. Dice probability: enumerate all outcomes exactly.
    m = re.search(r"odds of rolling (\d+) or higher", t)
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", t)
    if m and dice:
        threshold = int(m.group(1))
        dice = [(int(a), int(b)) for a, b in dice]
        code = (
            "from itertools import product\n"
            "from fractions import Fraction\n"
            "dice = %r\n"
            "total = 1\n"
            "for n, s in dice:\n"
            "    total *= n\n"
            "cnt = 0\n"
            "for combo in product(*[range(1, s + 1) for n, s in dice]):\n"
            "    if sum(combo) >= %d:\n"
            "        cnt += 1\n"
            "f = Fraction(cnt, total)\n"
            "print(str(f.numerator) + '/' + str(f.denominator) if f.denominator != 1 else str(f.numerator))\n"
            % (dice, threshold)
        )
        return _py(env, code)

    return None


HINT = """\
Write a short Python 3 program (standard library only, no input(), no files,
no randomness) that solves the task below and prints ONLY the final answer on
one line - no explanation, no labels, no words like "The answer is", no code
fences. The last line of stdout is compared exactly against the expected
answer, so print the bare answer and nothing else.

RULES:
- Read the task very carefully: identify exactly what is given and exactly
  what output format is asked for (a number? a fraction like a/b? a word? a
  full sentence? lowercase?).
- Do ALL computation in code. Never do arithmetic in your head and never
  hardcode a number you calculated mentally - write code that calculates it.

STRATEGIES that often apply:
- Probability / dice / combinatorics: ENUMERATE the full outcome space with
  itertools.product and count favourable outcomes. Use fractions.Fraction for
  exact probabilities and print it as numerator/denominator (Fraction already
  reduces). Example: for dice 1d20,1d12,1d9,1d5 and "20 or higher":
    from itertools import product
    from fractions import Fraction
    dice=[(20,1),(12,1),(9,1),(5,1)]
    sides=[s for n,s in dice for _ in range(n)]
    total=1
    for n,s in dice: total*=s**n
    cnt=sum(1 for c in product(*[range(1,s+1) for n,s in dice]) if sum(c)>=20)
    print(Fraction(cnt,total))
- String reversal ("spell backward"): s[::-1]. Do it in code, never by eye.
- Cipher (Caesar / ROT / shift): do NOT guess the shift. Write code that tries
  ALL 26 shifts and picks the most English-like result (score each shift by
  counting common words/bigrams like the, and, ing, ion, ent). Print the full
  decrypted text, preserving the case of the ciphertext.
- Number base conversion: parse with int(digits, source_base) - get the source
  base right (binary=2, octal=8, decimal=10, hexadecimal=16)! Then convert to
  the target base with a divmod loop. Use lowercase letters for digits > 9.
  Print ONLY the converted digit string.
- Counting problems (total legs, items, occurrences): hardcode a dictionary of
  the facts, e.g. legs = {"sheep": 4, "cat": 4, "horse": 4, "dog": 4,
  "spider": 8, "praying mantis": 6, "insect": 6, "bee": 6, "lobster": 10,
  "crab": 10, "slug": 0, "snail": 0, "snake": 0, "fish": 0, "chicken": 2,
  "duck": 2, "human": 2}, then sum count * value over every item mentioned.
  Match names flexibly (singular/plural, simple stemming).
- Algebra / logic word problems: translate each sentence into an equation as a
  comment, then solve in code (loop over candidate integers, or solve the
  equations step by step). Use every given number exactly once.
- Text transformation (sorting, deduplicating, reformatting, extracting): do
  it with string/list methods in code.
"""


def run_program(task, env, extra=""):
    """Ask the small model for a program, run it, return (answer, error)."""
    prompt = HINT + ("\n" + extra + "\n" if extra else "") + "\nTASK:\n" + task
    code = extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    if not code:
        return None, "no runnable code could be extracted from the reply"
    try:
        r = env.python(code)
    except Exception as e:
        return None, "program raised: " + str(e)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err:
        # A crashed program did not print the answer; treat as failure.
        return None, err[-400:]
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not lines:
        return None, err or "program printed nothing"
    return lines[-1], err


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First try deterministic handlers (cheap, no small-model calls).
    ans = direct_solve(task, env)
    if ans is not None:
        return ans
    ans, err = run_program(task, env)
    if ans is not None:
        return ans
    # One retry, telling the model what went wrong.
    retry = (
        "NOTE: a previous attempt at this task FAILED. Problem: " + err[:300] +
        "\nWrite a fresh, simpler, more careful program with a different "
        "approach. Make sure it runs without errors and prints ONLY the final "
        "answer on the last line, in exactly the requested format - no extra "
        "words, labels or sentences."
    )
    ans, _ = run_program(task, env, extra=retry)
    if ans is not None:
        return ans
    # Fallback: ask the small model directly.
    return env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0, max_tokens=400,
    ).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: "
        + str(r["got"]) for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "The current solve() first tries deterministic code handlers (word reversal, "
        "Caesar brute-force, base conversion, dice probability via full enumeration), "
        "then asks a small model to write a Python program (with strategy hints for "
        "probability, ciphers, base conversion, counting and word problems), runs it "
        "with env.python, treats a crash as failure, retries once with the error fed "
        "back, and falls back to asking the small model directly. Keep that strength "
        "(never trust the small model's mental arithmetic), but fix whatever made "
        "tasks below fail: wrong output format, program errors, bad code extraction, "
        "or tasks that need a different strategy. Consider adding more deterministic "
        "handlers or better hints, and make sure the program prints ONLY the answer.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Limits per task: at most 3 env.small calls "
        "(400 tokens each), at most 6 env.python runs.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one " + "`" * 3 + "python code block."
    )
    return extract(env.big(prompt))
