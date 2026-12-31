
"""Version 3: solve() prompts the small model with explicit strategy hints for
common task families (ciphers, base conversion, counting, probability, list
operations, word problems), runs the generated program with env.python, treats
a crash (stderr) as failure, and retries once with the error fed back. Falls
back to asking the small model directly. Arithmetic is always done by the
interpreter, never the model."""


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
  what output format is asked for.
- Apply the requested operation to the ACTUAL input in the task. The example
  in the task only shows the FORMAT of the answer - never copy the example's
  answer or echo the example's input.
- Do ALL computation in code. Never do arithmetic in your head and never
  hardcode a number you calculated mentally - write code that calculates it.
- Print the answer in exactly the format requested (watch for commas, spaces,
  decimal places, units).

STRATEGIES that often apply:
- Cipher (Caesar / ROT / shift): do NOT guess the shift. Write code that tries
  ALL 26 shifts and picks the most English-like result (score each shift by
  counting common words like THE, AND, IN, OF, IS, or by letter frequency).
  Print the full decrypted text, preserving the case of the ciphertext.
- Number base conversion: parse with int(digits, source_base) - get the
  source base right! Then convert to the target base with a divmod loop. Use
  lowercase letters for digit values above 9.
- Probability: "at least k successes in n fair trials" =
  sum(math.comb(n, i) for i in range(k, n + 1)) / 2**n (for coin flips).
  "exactly k" = math.comb(n, k) * p**k * (1-p)**(n-k). Print the result
  rounded to 10 decimal places (e.g. print(round(p, 10))). Do not approximate
  or guess - compute the full sum in code.
- Reverse a word: word[::-1]. Reverse a list of words: reverse the ORDER of
  the list (lst[::-1]) but keep each word unchanged, then join with ", ".
- Counting problems (total legs, items, occurrences): hardcode a dictionary
  of the facts, then sum count * value over every item mentioned in the task.
  EVERY item named in the task must appear in the dictionary. Known leg
  counts: legs = {"sheep": 4, "sheeps": 4, "cat": 4, "horse": 4, "dog": 4,
  "spider": 8, "scorpion": 8, "praying mantis": 6, "insect": 6, "insects": 6,
  "bee": 6, "firefly": 6, "fireflys": 6, "cockroach": 6, "cockroachs": 6,
  "lobster": 10, "lobsters": 10, "crab": 10, "slug": 0, "snail": 0,
  "snake": 0, "fish": 0, "chicken": 2, "chickens": 2, "duck": 2, "human": 2,
  "deer": 4, "deers": 4, "cow": 4, "cows": 4, "pig": 4, "goat": 4,
  "mouse": 4, "mice": 4, "elephant": 4, "ant": 6, "ants": 6, "beetle": 6,
  "butterfly": 6, "mosquito": 6, "fly": 6, "spiders": 8, "scorpions": 8}.
  If the task names an animal not in this dictionary, ADD an entry with its
  true leg count (most 4-legged mammals = 4, most insects/bugs = 6, arachnids
  like spiders/scorpions = 8, crustaceans like lobster/crab = 10, birds = 2,
  legless reptiles/fish/snails = 0).
- Algebra / logic word problems: translate each sentence into an equation as
  a comment, then solve in code (e.g. loop over candidate integers, or solve
  the equations step by step). Use every given number exactly once.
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
    ans, err = run_program(task, env)
    if ans is not None:
        return ans
    # One retry, telling the model what went wrong.
    retry = (
        "NOTE: a previous attempt at this task FAILED. Problem: " + err[:300] +
        "\nWrite a fresh, simpler, more careful program with a different "
        "approach. Make sure it runs without errors and always prints the "
        "final answer in exactly the requested format. Remember: operate on "
        "the ACTUAL input in the task, not on the example."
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
        "strategy hints for ciphers, base conversion, counting, probability and word "
        "problems), runs it with env.python, treats a crash as failure, retries once "
        "with the error fed back, and falls back to asking the small model directly. "
        "Keep that strength (never trust the small model's mental arithmetic), but fix "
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
    candidate = extract(env.big(prompt))
    # Try the candidate on fresh practice tasks; keep it only if it does better.
    try:
        rep = env.trial(candidate)
    except Exception:
        return source
    if rep.get("score", 0) > report["score"]:
        return candidate
    # One revision attempt, feeding the trial failures back.
    wrong2 = [r for r in rep.get("results", []) if not r.get("correct")][:4]
    cases2 = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: "
        + str(r.get("got")) for r in wrong2
    )
    try:
        revised = extract(env.big(
            prompt + "\n\nA REVISED VERSION SCORED " + str(rep.get("score"))
            + " ON PRACTICE TASKS. ITS FAILURES:\n" + cases2
            + "\n\nProduce an improved complete file in one " + "`" * 3
            + "python code block."
        ))
        rep2 = env.trial(revised)
        if rep2.get("score", 0) > report["score"]:
            return revised
    except Exception:
        pass
    return source
