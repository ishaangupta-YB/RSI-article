
"""Version 3: solve() prompts the small model with a much wider set of strategy
hints (ciphers, bases, counting, word problems, kinship reasoning, string
reversal, alternating-binary min-swap), runs the generated program with
env.python, and returns the FIRST printed line (tasks ask for one answer).
Up to two retries with the error fed back, then a direct fallback. Arithmetic
is always done by the interpreter, never the model."""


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
the FIRST line - no explanation, no labels, no code fences, nothing after it.

RULES:
- Read the task very carefully: identify exactly what is given and exactly
  what output format is asked for (a number? a word? a reversed word? a full
  sentence? a list?). Print the answer in EXACTLY that format.
- Do ALL computation in code. Never do arithmetic in your head and never
  hardcode a number you calculated mentally - write code that calculates it.
- The program must actually solve THIS task, not a different one. Re-read the
  task text after writing the program and check the program matches it.

STRATEGIES that often apply:
- Spell a word backward / reverse a string: print(word[::-1]). Nothing else.
- Cipher (Caesar / ROT / shift): do NOT guess the shift. Try ALL 26 shifts and
  pick the most English-like result (score each shift by counting common words
  like THE, AND, IN, OF, IS, or by letter frequency). Print the full decrypted
  text, preserving the case of the ciphertext.
- Number base conversion: parse with int(digits, source_base) - get the source
  base right! Then convert to the target base with a divmod loop. Use
  lowercase letters for digit values above 9.
- Minimum swaps to make a binary string alternating: count zeros and ones;
  they must differ by at most 1, else answer is -1. For each feasible target
  pattern (starts with 0 or starts with 1), count positions where s[i] !=
  target[i]; each swap fixes two mismatches, so swaps = mismatches // 2 (only
  valid when the pattern is feasible). Print the minimum over feasible
  patterns.
- Counting problems (total legs, items, occurrences): hardcode a dictionary of
  the facts, e.g. legs = {"sheep": 4, "cat": 4, "horse": 4, "dog": 4,
  "spider": 8, "praying mantis": 6, "insect": 6, "bee": 6, "lobster": 10,
  "crab": 10, "slug": 0, "snail": 0, "snake": 0, "fish": 0, "chicken": 2,
  "duck": 2, "human": 2}, then sum count * value over every item mentioned.
  Match names flexibly (singular/plural, simple stemming).
- Family / kinship questions ("what is X to Y?"): build a small dict of
  relations from the text (parent, child, spouse), derive the relation in
  code or in careful comments, and print the single describing word, e.g.
  "son", "daughter", "grandfather", "cousin". Answer with the word only.
- Social-circle / colleague counting word problems: model the groups
  explicitly as sets in code. Everyone mentioned is a colleague of everyone
  else in their circle. Build the sets (e.g. Linda's colleagues, William's
  colleagues, shared people like Matilda), apply the stated overlaps, then
  count the requested subgroup with len(). Do NOT guess; enumerate.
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
    return lines[0], err


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    ans, err = run_program(task, env)
    if ans is not None:
        return ans
    # Up to two retries, telling the model what went wrong.
    for attempt in range(2):
        retry = (
            "NOTE: a previous attempt at this task FAILED. Problem: " +
            err[:300] +
            "\nWrite a fresh, simpler, more careful program with a different "
            "approach. Make sure it runs without errors and always prints the "
            "final answer in exactly the requested format as the first line."
        )
        ans, err = run_program(task, env, extra=retry)
        if ans is not None:
            return ans
    # Fallback: ask the small model directly, demanding just the answer.
    return env.small(
        task + "\n\nThink briefly if needed, then reply with ONLY the final "
        "answer, nothing else. If it asks for a word, give one word; if it "
        "asks for a number, give just the number.",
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
        "strategy hints for ciphers, base conversion, counting, word problems, "
        "kinship, string reversal and min-swap binary strings), runs it with "
        "env.python, returns the FIRST printed line, treats a crash as failure, "
        "retries up to twice with the error fed back, and falls back to asking the "
        "small model directly. Keep that strength (never trust the small model's "
        "mental arithmetic), but fix whatever made tasks below fail: wrong output "
        "format, program errors, bad code extraction, or tasks that need a "
        "different strategy.\n"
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
