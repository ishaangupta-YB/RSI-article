
"""Version 3: solve() prompts the small model with explicit strategy hints for
common task families (ciphers, base conversion, counting, word problems,
probability/dice, bitwise/hex arithmetic, string manipulation), runs the
generated program with env.python, retries with the error fed back, and falls
back to asking the small model directly. Arithmetic is always done by the
interpreter, never the model. Fixes vs v2: stderr no longer discards a
successfully printed answer; much richer strategy hints (dice probability by
brute force, hex/bit ops with exact output format, string reversal, reduced
fractions); stronger output-format emphasis; retry prompt includes the task's
own wording about the required format."""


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


HINT = """\
Write a short Python 3 program (standard library only, no input(), no files,
no randomness) that solves the task below and prints ONLY the final answer on
one line - no explanation, no labels, no code fences.

RULES:
- Read the task very carefully: identify exactly what is given and exactly
  what output format is asked for. Match the requested format character for
  character (e.g. if it asks for hex with a 0x prefix, print hex(n) which
  gives lowercase 0x...; if it asks for a reduced fraction, print a/b reduced
  with math.gcd; if it asks for a plain number, print just the number).
- Do ALL computation in code. Never do arithmetic in your head and never
  hardcode a number you calculated mentally - write code that calculates it.
- If the task mentions an example, follow the example's format exactly.

STRATEGIES that often apply:
- Cipher (Caesar / ROT / shift): do NOT guess the shift. Write code that tries
  ALL 26 shifts and picks the most English-like result (score each shift by
  counting common words like THE, AND, IN, OF, IS, or by letter frequency).
  Print the full decrypted text, preserving the case of the ciphertext.
- Number base conversion: parse with int(digits, source_base) - get the
  source base right! Then convert to the target base with a divmod loop. Use
  lowercase letters for digit values above 9. Strip any "0b"/"0x" prefix and
  handle negative numbers.
- Hexadecimal / bitwise tasks: write the expression in code exactly as given
  (0x7555 << 2 etc.). Print with hex() for hex output, bin() for binary.
  If the task says answers may be negative and to reply as a negative value,
  compute the value normally (Python ints are unbounded) and print hex(v) or
  str(v) as requested - do NOT use two's complement unless asked.
- Dice / probability tasks: brute force with itertools.product over every
  outcome (range(1, sides+1) for each die), count the outcomes meeting the
  condition, and print the probability as a REDUCED fraction using
  math.gcd: "{}/{}".format(count//g, total//g). Never hardcode a guess.
- Counting problems (total legs, items, occurrences): hardcode a dictionary of
  the facts, e.g. legs = {"sheep": 4, "cat": 4, "horse": 4, "dog": 4,
  "spider": 8, "praying mantis": 6, "insect": 6, "bee": 6, "lobster": 10,
  "crab": 10, "slug": 0, "snail": 0, "snake": 0, "fish": 0, "chicken": 2,
  "duck": 2, "human": 2}, then sum count * value over every item mentioned.
  Match names flexibly (singular/plural, simple stemming).
- Algebra / logic word problems: translate each sentence into an equation as a
  comment, then solve in code (e.g. loop over candidate integers, or solve the
  equations step by step). Use every given number exactly once.
- Simple string tasks (reverse a word, sort words, uppercase, count letters):
  use slicing and methods, e.g. word[::-1] reverses a string. Apply the
  operation to THE GIVEN WORD, never to the example word.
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
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if lines:
        # A printed answer counts even if the program also warned on stderr.
        return lines[-1], err
    if err:
        return None, err[-400:]
    return None, "program printed nothing"


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    low = task.lower()
    extra = ""
    # Targeted reminders for families that failed before.
    if "base-" in low or "base " in low or "convert" in low and "base" in low:
        extra += ("REMINDER: this is a base conversion. Parse with "
                  "int(text, source_base) then convert with a divmod loop; "
                  "print only the digit string in the target base.\n")
    if "1d" in low or "dice" in low or "die" in low or "odds" in low:
        extra += ("REMINDER: dice probability - brute force every outcome with "
                  "itertools.product(range(1, sides+1), ...) and print the "
                  "reduced fraction with math.gcd.\n")
    if "hex" in low or "0x" in low or "<<" in low or ">>" in low:
        extra += ("REMINDER: bitwise/hex - compute the expression in code and "
                  "print exactly the format requested (hex(v) gives lowercase "
                  "0x...; negatives as a minus sign if the task says so).\n")
    if "backward" in low or "reverse" in low:
        extra += ("REMINDER: reverse the GIVEN word with slicing "
                  "(word[::-1]); the example is only a format illustration.\n")
    ans, err = run_program(task, env, extra=extra)
    if ans is not None:
        return ans
    # One retry, telling the model what went wrong.
    retry = (
        "NOTE: a previous attempt at this task FAILED. Problem: " + err[:300] +
        "\nWrite a fresh, simpler, more careful program with a different "
        "approach. Make sure it runs without errors and always prints the "
        "final answer in exactly the requested format (re-read the task's "
        "own wording about the format and any example it gives)."
    )
    ans, _ = run_program(task, env, extra=retry)
    if ans is not None:
        return ans
    # Fallback: ask the small model directly.
    return env.small(task + "\n\nReply with only the final answer.",
                     temperature=0.0, max_tokens=400)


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
        "The current solve() asks a small model to write a Python program (with "
        "strategy hints for ciphers, base conversion, counting, word problems, dice "
        "probability and bitwise/hex tasks), runs it with env.python, keeps a printed "
        "answer even if stderr is nonempty, retries once with the error fed back, and "
        "falls back to asking the small model directly. Keep that strength (never "
        "trust the small model's mental arithmetic), but fix whatever made tasks "
        "below fail: wrong output format, program errors, bad code extraction, or "
        "tasks that need a different strategy.\n"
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
