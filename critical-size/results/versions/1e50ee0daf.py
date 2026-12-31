
"""Version 3: solve() prompts the small model with expanded strategy hints
(more animals in the legs table, family-relation reasoning, hex/bitwise
formatting rules, exact-output-format rules), runs the generated program with
env.python, retries once with the error fed back, then falls back to a
direct small-model answer. Arithmetic is always done by the interpreter."""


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
  what output format is asked for. Print the answer in EXACTLY that format
  (hex with 0x prefix if asked for hexadecimal, plain integer if asked for a
  number, single word if asked for a word, etc.).
- Do ALL computation in code. Never do arithmetic in your head and never
  hardcode a number you calculated mentally - write code that calculates it.

STRATEGIES that often apply:
- Cipher (Caesar / ROT / shift): do NOT guess the shift. Write code that tries
  ALL 26 shifts and picks the most English-like result (score each shift by
  counting common words like THE, AND, IN, OF, IS, or by letter frequency).
  Print the full decrypted text, preserving the case of the ciphertext.
- Number base conversion: parse with int(digits, source_base) - get the source
  base right! Then convert to the target base with a divmod loop. Use
  lowercase letters for digit values above 9.
- Hex / bitwise arithmetic tasks: compute the expression in Python exactly as
  written (Python ints are unbounded, so just evaluate it). If the answer
  should be shown as a signed value in hex, format with:
    def to_hex(v):
        return hex(v) if v >= 0 else "-0x%x" % (-v)
  and print to_hex(value). Keep the 0x prefix if the question uses it.
- Counting problems (total legs, items, occurrences): hardcode a dictionary of
  the facts, then sum count * value over every item mentioned. Match names
  flexibly (singular/plural, simple stemming: strip a trailing 's' or 'es').
  Known leg counts: mammal/four-legged = 4 (sheep, cat, horse, dog, giraffe,
  lion, cow, pig, goat, rabbit, deer, elephant, mouse, bear, fox, tiger,
  zebra, kangaroo, monkey, donkey, camel, llama, antelope, buffalo, wolf),
  insects = 6 (insect, bee, ant, fly, wasp, butterfly, moth, flea, beetle,
  mosquito, grasshopper, dragonfly, cricket, termite, cockroach,
  praying mantis), arachnids = 8 (spider, scorpion, tick, mite),
  myriapods/woodlouse-like crustaceans = 14 (woodlouse, centipede 100 legs
  is not literal - use 14 for woodlouse/pillbug, 100 for centipede,
  millipede 750), birds = 2 (chicken, duck, bird, penguin, owl, eagle),
  humans/apes = 2, fish = 0 (fish, shark, salmon, tuna), snake = 0,
  reptiles = 4 (lizard, crocodile, turtle, tortoise, snake 0),
  amphibians = 4 (frog, toad, salamander), soft-bodied = 0 (jellyfish,
  slug, snail, worm, starfish, octopus, squid, jelly fish, sea urchin),
  lobster/crab/shrimp/decapod crustaceans = 10, millipede = 750.
  If an animal is unknown, reason about its class before defaulting.
- Family relations: build the family tree in code as a dict of people ->
  (father, mother) or children lists, then answer the question by checking
  the relation directly (child, sibling, parent, grandparent, aunt/uncle,
  cousin). E.g. "How many sisters does X's brother have?" - count the
  females sharing a parent with X's brother, being careful about whether X
  counts (a sister of the brother includes X if X is female).
  "What relation is A to B?" -> one word: daughter, son, mother, father,
  sister, brother, wife, husband, grandmother, grandfather, aunt, uncle,
  niece, nephew, cousin, granddaughter, grandson.
- Algebra / logic word problems: translate each sentence into an equation as a
  comment, then solve in code (e.g. loop over candidate integers, or solve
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
        "final answer in exactly the requested format."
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
        "strategy hints for ciphers, base conversion, counting, family relations, "
        "hex/bitwise formatting and word problems), runs it with env.python, treats "
        "a crash as failure, retries once with the error fed back, and falls back "
        "to asking the small model directly. Keep that strength (never trust the "
        "small model's mental arithmetic), but fix whatever made tasks below fail: "
        "wrong output format, program errors, bad code extraction, or tasks that "
        "need a different strategy.\n"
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
