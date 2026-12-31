
"""Version 3: solve() prompts the small model with explicit strategy hints for
common task families (ciphers, base conversion, counting, word problems,
probability as reduced fractions, bit-manipulation/hex arithmetic, string
rearrangement), demands the exact output format, runs the generated program
with env.python, treats a crash as failure, and retries with the error fed
back. Falls back to asking the small model directly. Arithmetic is still
always done by the interpreter, never the model."""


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
  what output format is asked for. Print the answer in EXACTLY the requested
  format (e.g. reduced fraction "a/b", hex with "0x" prefix, no units unless
  asked, plain integer). If the task shows an example of the format, match it.
- Do ALL computation in code. Never do arithmetic in your head and never
  hardcode a number you calculated mentally - write code that calculates it.
- Wrap the whole program in try/except is NOT needed; just make it correct.

STRATEGIES that often apply:
- Dice / probability / odds: enumerate ALL outcomes with itertools.product and
  count the favourable ones. Use fractions.Fraction so the result is reduced,
  and print it as f"{f.numerator}/{f.denominator}". Example:
  from fractions import Fraction; from itertools import product
  total = 0; good = 0
  for roll in product(range(1,21), range(1,15), range(1,10), range(1,8)):
      total += 1
      if sum(roll) >= 29: good += 1
  f = Fraction(good, total); print(f"{f.numerator}/{f.denominator}")
- Number base conversion / hex / bitwise arithmetic: parse with int(s, base)
  (int("0x4f70", 16) or int("4f70", 16) both work). Bitwise ops in Python are
  on unlimited signed integers, so just compute the expression with the real
  operators (>>, &, |, ^, ~). For a NEGATIVE result the task usually wants a
  minus sign in the target base, e.g. print with a helper that formats
  negatives as "-" + digits of abs(value). Print lowercase hex with 0x prefix
  unless told otherwise.
- Cipher (Caesar / ROT / shift): do NOT guess the shift. Write code that tries
  ALL 26 shifts and picks the most English-like result (score each shift by
  counting common words like THE, AND, IN, OF, IS, or by letter frequency).
  Print the full decrypted text, preserving the case of the ciphertext.
- Number base conversion of a value: parse with int(digits, source_base),
  then convert to the target base with a divmod loop. Use lowercase letters
  for digit values above 9.
- Counting problems (total legs, items, occurrences): hardcode a dictionary of
  the facts, e.g. legs = {"sheep": 4, "cat": 4, "horse": 4, "dog": 4,
  "spider": 8, "praying mantis": 6, "insect": 6, "bee": 6, "lobster": 10,
  "crab": 10, "slug": 0, "snail": 0, "snake": 0, "fish": 0, "chicken": 2,
  "duck": 2, "human": 2}, then sum count * value over every item mentioned.
  Match names flexibly (singular/plural, simple stemming).
- Word problems with several actors/quantities: restate each sentence as an
  equation in a comment, being careful about "more than" (X ate 9 more than
  her means X = her + 9), then compute in code with plain variables.
- Minimum swaps to make a binary string alternating: let n = len(s),
  ones = s.count("1"). If abs(ones - n/2) makes neither "0101..." nor
  "1010..." possible (i.e. for even n both need ones == n//2; for odd n the
  pattern starting with the majority char is needed), answer is -1. Otherwise
  for each feasible target pattern t, count mismatches: a = number of
  positions where s[i]=="1" and t[i]=="0", b = where s[i]=="0" and t[i]=="1".
  Minimum swaps for that target is max(a, b) (each swap fixes one of each, or
  one mismatch by swapping a correct char out). Answer = min over feasible
  targets. Compute this in code, not in your head.
- Algebra / logic word problems: translate each sentence into an equation as a
  comment, then solve in code (e.g. loop over candidate integers, or solve the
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
    # Attempt 1: straightforward program.
    ans, err = run_program(task, env)
    if ans is not None:
        return ans
    # Attempt 2: tell the model what went wrong and ask for a different approach.
    retry = (
        "NOTE: a previous attempt at this task FAILED. Problem: " + err[:300] +
        "\nWrite a fresh, simpler, more careful program with a different "
        "approach. Re-read the task and make sure the program prints the "
        "final answer in exactly the requested format, with no extra text."
    )
    ans, err2 = run_program(task, env, extra=retry)
    if ans is not None:
        return ans
    # Attempt 3: last program attempt, emphasising format and simplicity.
    retry2 = (
        "NOTE: two previous programs FAILED. Last problem: " + err2[:200] +
        "\nKeep the program EXTREMELY simple and self-contained: compute the "
        "answer step by step with plain variables and print it once. Double "
        "check the exact output format the task demands."
    )
    ans, _ = run_program(task, env, extra=retry2)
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
        "strategy hints for ciphers, base conversion, counting, probability, "
        "bit-manipulation and word problems), runs it with env.python, treats a crash "
        "as failure, retries with the error fed back, and falls back to asking the "
        "small model directly. Keep that strength (never trust the small model's "
        "mental arithmetic), but fix whatever made tasks below fail: wrong output "
        "format, program errors, bad code extraction, or tasks that need a different "
        "strategy. Consider adding new strategy hints for task families seen in the "
        "failures, and making the retry loop smarter.\n"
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
