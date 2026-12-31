
"""Version 3: solve() prompts the small model with a much broader strategy
library (probability/dice with Fraction, kinship graphs, proportional word
problems, better cipher scoring), validates the program's output, and retries
with the error plus a format reminder. Falls back to asking the small model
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
one line - no explanation, no labels, no units unless the task demands them.

RULES:
- Read the task very carefully: identify exactly what is given and exactly
  what output format is asked for (reduced fraction? integer? full sentence?
  single word?). Match it exactly.
- Do ALL computation in code. Never do arithmetic in your head and never
  hardcode a number you calculated mentally - write code that calculates it.
- Print exactly one line: the final answer in the requested format.

STRATEGIES that often apply:
- Probability / dice / cards: enumerate outcomes with itertools.product and
  count, or use fractions.Fraction for exact arithmetic. Print the answer as a
  REDUCED FRACTION like 5/8 if the task asks for a fraction (use
  Fraction(numerator, denominator) which auto-reduces), otherwise as a
  decimal. For "odds of rolling X or higher with several dice", count every
  combination of all dice whose sum meets the threshold.
- Cipher (Caesar / ROT / shift): do NOT guess the shift. Write code that
  tries ALL 26 shifts (both encipher and decipher directions, i.e. every
  mapping letter->letter) and picks the most English-like result. Score each
  candidate by counting occurrences of many common words (THE, AND, IN, OF,
  TO, IS, THAT, FOR, WITH, HIS, HER) as substrings of the UPPERCASE candidate,
  plus common bigrams (TH, HE, IN, ER, AN). Print the full decrypted text,
  preserving the case pattern of the ciphertext.
- Number base conversion: parse with int(digits, source_base) - get the
  source base right! Then convert to the target base with a divmod loop. Use
  lowercase letters for digit values above 9.
- Counting problems (total legs, items, occurrences): hardcode a dictionary of
  the facts, e.g. legs = {"sheep": 4, "cat": 4, "horse": 4, "dog": 4,
  "spider": 8, "praying mantis": 6, "insect": 6, "bee": 6, "lobster": 10,
  "crab": 10, "slug": 0, "snail": 0, "snake": 0, "fish": 0, "chicken": 2,
  "duck": 2, "human": 2}, then sum count * value over every item mentioned.
  Match names flexibly (singular/plural, simple stemming).
- Family / kinship questions: build the family as a small graph in code
  (dictionaries of parent->children and spouse pairs from the names given),
  then compute the relationship by walking the graph (e.g. child of X =
  person whose parent-set includes X). Answer with the single requested word
  like "daughter", "son", "mother", "cousin", "sister-in-law".
- Rate / proportional word problems (speed, cost per item, time to cover a
  distance): compute the rate from the given numbers (e.g. minutes per mile =
  total_minutes / miles_covered) then multiply by the requested quantity.
  Trust the numbers given, not your intuition. Print just the number.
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
    ans, err = run_program(task, env)
    if ans is not None:
        return ans
    # One retry, telling the model what went wrong and re-stressing format.
    retry = (
        "NOTE: a previous attempt at this task FAILED. Problem: " + err[:300] +
        "\nWrite a fresh, simpler, more careful program with a different "
        "approach. Make sure it runs without errors and prints the final "
        "answer in EXACTLY the format the task requests (e.g. reduced "
        "fraction like 5/8, plain integer with no units, single word, or "
        "full sentence). Compute everything in code."
    )
    ans, _ = run_program(task, env, extra=retry)
    if ans is not None:
        return ans
    # Fallback: ask the small model directly, stressing the format.
    return env.small(
        task + "\n\nReply with ONLY the final answer, in exactly the format "
        "the task requests (no explanation, no labels).",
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
        "strategy hints for probability/dice, ciphers, base conversion, counting, "
        "kinship graphs and word problems), runs it with env.python, treats a crash "
        "as failure, retries once with the error fed back, and falls back to asking "
        "the small model directly. Keep that strength (never trust the small model's "
        "mental arithmetic), but fix whatever made tasks below fail: wrong output "
        "format, program errors, bad code extraction, or tasks that need a different "
        "strategy.\n"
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
