
"""Version 3: solve() still never trusts the small model's arithmetic: it asks
the small model to write a program, runs it with env.python, and retries with
the error fed back. Improvements: a much richer strategy/hint block (expanded
animal-legs dictionary with a 4-leg default, exact rules for alternating-binary
swaps, hex/bitwise arithmetic formatting, chi-squared Caesar solving), better
code extraction, and output sanity checks."""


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
  what output format is asked for (hex with 0x prefix? uppercase? a number?
  a phrase? a list?). Print the answer in EXACTLY that format.
- Do ALL computation in code. Never do arithmetic in your head and never
  hardcode a number you calculated mentally - write code that calculates it.

STRATEGIES that often apply:
- Caesar / ROT cipher: do NOT guess the shift. Try ALL 26 shifts and score
  each by English letter frequency chi-squared, e.g.
    freq = [8.17,1.49,2.78,4.25,12.70,2.23,2.02,6.09,6.97,0.15,0.77,4.03,
            2.41,6.75,7.51,1.93,0.10,5.99,6.33,9.06,2.76,0.98,2.36,0.15,
            1.97,0.07]
    score = sum over letters of (observed_pct - expected_pct)**2 / expected_pct
  (lower is better). Also add a bonus if common words THE/AND/IN/OF appear.
  Print the full decrypted text, preserving the case and spacing of the input.
- Hex / bitwise arithmetic: compute with Python ints (0x... literals work),
  apply << >> & | ^ - with correct precedence using parentheses, then print
  hex(value). If the value is negative print it as -0x... (e.g. via
  ('-0x%x' % -v) when v<0, else hex(v)). Use lowercase hex digits.
- Number base conversion: parse with int(digits, source_base) - get the
  source base right! Convert to the target base with a divmod loop, lowercase
  digits above 9.
- Alternating binary string minimum swaps: count zeros and ones. If the
  counts differ by more than 1 the answer is -1. Otherwise the minimum number
  of swaps equals min over the two valid target patterns of
  (number of mismatched positions) // 2. Compute this in code.
- Counting problems (total legs, items, occurrences): use a big dictionary of
  facts and a sensible DEFAULT when a creature is missing. Example:
    legs = {"lion":4,"lioness":4,"tiger":4,"bear":4,"wolf":4,"fox":4,"dog":4,
      "cat":4,"horse":4,"cow":4,"bull":4,"sheep":4,"goat":4,"deer":4,"elephant":4,
      "giraffe":4,"zebra":4,"camel":4,"pig":4,"rat":4,"mouse":4,"rabbit":4,
      "kangaroo":4,"monkey":4,"ape":4,"donkey":4,"mule":4,"leopard":4,"cheetah":4,
      "jaguar":4,"panda":4,"koala":4,"hamster":4,"ferret":4,"otter":4,"badger":4,
      "raccoon":4,"skunk":4,"squirrel":4,"hedgehog":4,"rhino":4,"hippo":4,
      "scorpion":8,"spider":8,"tarantula":8,"octopus":8,"butterfly":6,"moth":6,
      "bee":6,"wasp":6,"ant":6,"firefly":6,"fly":6,"mosquito":6,"beetle":6,
      "grasshopper":6,"cricket":6,"dragonfly":6,"praying mantis":6,"mantis":6,
      "cockroach":6,"termite":6,"aphid":6,"cicada":6,"ladybug":6,"lobster":10,
      "crab":10,"shrimp":10,"centipede":100,"millipede":400,"jellyfish":0,
      "sea slug":0,"slug":0,"snail":0,"snake":0,"fish":0,"whale":0,"dolphin":0,
      "seal":0,"shark":0,"worm":0,"chicken":2,"duck":2,"goose":2,"bird":2,
      "owl":2,"eagle":2,"penguin":2,"ostrich":2,"flamingo":2,"human":2,
      "person":2}
    DEFAULT = 4 legs for any unlisted animal.
  For each item in the task, strip plural endings ('s', 'es', 'ss'->'s',
  'ys'->'y', 'ies'->'y', 'flys'/'flies'->'fly') and look it up
  case-insensitively; if still unknown use the default. Sum count * value.
- Algebra / logic word problems: translate each sentence into an equation as a
  comment, then solve in code (loop over candidate integers, or solve step by
  step). Use every given number exactly once.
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
        "final answer in exactly the requested format. Wrap the whole program "
        "in try/except so it still prints something (e.g. a best-effort "
        "answer) even if part of the logic fails."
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
