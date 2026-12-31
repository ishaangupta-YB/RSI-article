
"""Version 3: solve() prompts the small model with explicit strategy hints for
common task families (ciphers with direction handling, exact probability by
enumeration, base conversion, counting, word problems, list/string reformatting),
runs the generated program with env.python, treats a crash as failure, and
retries once with the error fed back. Falls back to asking the small model
directly. Arithmetic is always done by the interpreter, never the model."""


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
- Read the task very carefully, to the very last word. Identify exactly what is
  given and exactly what output format is asked for (fraction? decimal? list?
  uppercase? comma separated?). Match the requested format EXACTLY.
- Output every item asked for, in the requested order and with the requested
  separators. Never drop, reorder, lowercase, or reformat items unless told to.
- Do ALL computation in code. Never do arithmetic in your head and never
  hardcode a number you calculated mentally - write code that calculates it.
- Read inequalities precisely: "at least N" means >= N, "more than N" means
  > N, "N or fewer" means <= N. Off-by-one errors here are the #1 failure.

STRATEGIES that often apply:
- Probability / counting outcomes: if the sample space is small (say under
  200000), ENUMERATE it exhaustively with itertools.product or nested loops and
  count. Example for dice: for roll in itertools.product(range(1,21),range(1,9),range(1,7),range(1,3)):
  count if sum(roll) >= target. Divide by the total number of outcomes.
  If a reduced fraction is requested, use fractions.Fraction and print it as
  f"{f.numerator}/{f.denominator}". If a decimal is requested, print the exact
  decimal (e.g. count/total) not a rounded value.
- Cipher (Caesar / ROT / shift): do NOT guess the shift. Write code that tries
  ALL 26 shifts in BOTH directions (a Caesar encryption shifts letters forward;
  decryption shifts backward, so also try -k for each k) and picks the most
  English-like result: score each candidate by counting common words like THE,
  AND, IN, OF, IS, WAS, and by letter frequency. Print the full decrypted text
  preserving the case and spacing of the ciphertext exactly. Do not lowercase
  the text unless the task says so.
- Number base conversion: parse with int(digits, source_base) - get the source
  base right! Then convert to the target base with a divmod loop. Use
  lowercase letters for digit values above 9.
- Counting problems (total legs, items, occurrences): hardcode a dictionary of
  the facts, e.g. legs = {"sheep": 4, "cat": 4, "horse": 4, "dog": 4,
  "spider": 8, "praying mantis": 6, "insect": 6, "bee": 6, "lobster": 10,
  "crab": 10, "slug": 0, "snail": 0, "snake": 0, "fish": 0, "chicken": 2,
  "duck": 2, "human": 2}, then sum count * value over every item mentioned.
  Match names flexibly (singular/plural, simple stemming).
- Algebra / logic word problems: translate each sentence into an equation as a
  comment, then solve in code (e.g. loop over candidate integers, or solve the
  equations step by step). Use every given number exactly once.
- List / string transformation (reverse, sort, deduplicate, reformat,
  extract): build the result with list/string methods in code, keep EVERY
  element (including numbers, proper nouns, capitalization exactly as given),
  and print it joined in the exact requested format (e.g. ", ".join(items)).
- Sequences / patterns: write code that generates the sequence term by term
  rather than guessing a closed form.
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
    ans, err = run_program(task, env)
    if ans is not None:
        return ans
    # One retry, telling the model what went wrong.
    retry = (
        "NOTE: a previous attempt at this task FAILED. Problem: " + err[:300] +
        "\nWrite a fresh, simpler, more careful program with a different "
        "approach. Make sure it runs without errors and always prints the "
        "final answer on the last line in exactly the requested format "
        "(copy punctuation, capitalization, separators and item order from "
        "the task statement)."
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
        "strategy hints for ciphers, probability by enumeration, base conversion, "
        "counting, word problems and list/string reformatting), runs it with "
        "env.python, treats a crash as failure, retries once with the error fed "
        "back, and falls back to asking the small model directly. Keep that "
        "strength (never trust the small model's mental arithmetic), but fix "
        "whatever made tasks below fail: wrong output format, program errors, bad "
        "code extraction, or tasks that need a different strategy.\n"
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
