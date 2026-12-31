
"""Version 3: solve() prompts the small model with explicit strategy hints for
common task families (ciphers, base conversion, counting, word problems, text
transformation, hex/bit formatting), runs the generated program with
env.python, treats a crash as failure, and retries once with the error fed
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
  what output format is asked for (comma-separated list? hex with 0x? signed
  decimal? reversed spelling?). Print the answer in EXACTLY that format.
- Do ALL computation in code. Never do arithmetic in your head and never
  hardcode a number you calculated mentally - write code that calculates it.
- If the task gives a list of things, build the list in code and transform it
  in code (reverse it, sort it, count it). Never reorder or recompute a list
  in your head.
- For hex output: print hex(value) for non-negative values; for negative
  values print "-" + hex(abs(value)) (e.g. -0x7f32), never two's complement.
- For "spell this word backward": print word[::-1] computed in code.
- For "reverse this list of words": reverse the list ORDER in code
  (lst[::-1]), keeping each word intact, then join with ", ".

STRATEGIES that often apply:
- Cipher (Caesar / ROT / shift): do NOT guess the shift. Write code that tries
  ALL 26 shifts and picks the most English-like result (score each shift by
  counting common words like THE, AND, IN, OF, IS, or by letter frequency).
  Print the full decrypted text, preserving the case of the ciphertext.
- Number base conversion: parse with int(digits, source_base) - get the
  source base right! Then convert to the target base with a divmod loop. Use
  lowercase letters for digit values above 9. Bit expressions with << and >>
  can be evaluated directly in Python; be careful with signed/negative
  formatting as described above.
- Counting problems (total legs, items, occurrences): hardcode a dictionary
  of the facts, e.g. legs = {"spider": 8, "ant": 6, "beetle": 6,
  "cockroach": 6, "grasshopper": 6, "wasp": 6, "bee": 6, "insect": 6,
  "praying mantis": 6, "fly": 6, "mosquito": 6, "butterfly": 6,
  "dragonfly": 6, "centipede": 100, "millipede": 1000, "horse": 4,
  "cow": 4, "sheep": 4, "goat": 4, "pig": 4, "dog": 4, "cat": 4, "fox": 4,
  "rabbit": 4, "mouse": 4, "elephant": 4, "lion": 4, "bear": 4, "deer": 4,
  "frog": 4, "turtle": 4, "lizard": 4, "chicken": 2, "duck": 2, "bird": 2,
  "human": 2, "lobster": 10, "crab": 10, "slug": 0, "snail": 0, "snake": 0,
  "fish": 0, "worm": 0}, then sum count * value over every item mentioned.
  Match names flexibly: singularize plurals (strip trailing "s" or "es",
  handle "cockroachs" -> "cockroach") before looking up.
- Algebra / logic word problems: translate each sentence into an equation as a
  comment, then solve in code (e.g. loop over candidate integers, or solve
  the equations step by step). Use every given number exactly once.
- Text transformation (sorting, deduplicating, reformatting, extracting,
  reversing, palindromes, anagrams): do it with string/list methods in code.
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
        "final answer in exactly the requested format (match the format of "
        "the expected answer: separators, base prefixes, sign placement)."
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
        "strategy hints for ciphers, base conversion, counting and word problems), "
        "runs it with env.python, treats a crash as failure, retries once with the "
        "error fed back, and falls back to asking the small model directly. Keep "
        "that strength (never trust the small model's mental arithmetic), but fix "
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
