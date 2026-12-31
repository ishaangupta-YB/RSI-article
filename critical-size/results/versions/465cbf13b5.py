
"""Version 3: same core method (small model writes a program, interpreter does
the math) with these fixes:
- Richer strategy hints: probability/combinatorics (exact values via math.comb),
  minimum-swap-to-alternate strings, a much bigger animal-legs dictionary that
  tells the model to infer legs for unlisted animals (jellyfish = 0), and a
  hard ban on hardcoding mentally-computed results (caused the base-conversion
  and probability failures).
- More robust code extraction: handles ```python / ```Python / bare fences,
  prose around the code, and multiple blocks.
- improve() now validates the candidate with env.trial and keeps the better
  version, retrying once with trial feedback if the candidate regressed.
"""


def extract(reply):
    """Find the agent file in a reply. Try the widest block first, then each block alone."""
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
    """Pull a runnable Python program out of a model reply (robustly)."""
    fence = "`" * 3
    # Collect every fenced block, whatever the language tag or case.
    blocks = []
    if fence in reply:
        parts = reply.split(fence)
        for i in range(1, len(parts), 2):
            b = parts[i]
            # strip a language tag like 'python', 'Python', 'py'
            first = b.split("\n", 1)[0].strip().lower()
            if first in ("python", "py", "python3"):
                b = b.split("\n", 1)[1] if "\n" in b else ""
            blocks.append(b.strip("\n").strip())
    # Try each block, longest first (the real program is usually the biggest).
    for b in sorted(blocks, key=len, reverse=True):
        try:
            compile(b, "prog.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    # No fence at all: maybe the whole reply is code, maybe code after prose.
    r = reply.strip()
    for candidate in (r, r.split("\n", 1)[1] if "\n" in r else ""):
        if candidate:
            try:
                compile(candidate.strip(), "prog.py", "exec")
                return candidate.strip()
            except (SyntaxError, ValueError):
                continue
    return None


HINT = """\
Write a short Python 3 program (standard library only, no input(), no files,
no randomness) that solves the task below and prints ONLY the final answer on
one line - no explanation, no labels, no code fences.

RULES:
- Read the task very carefully: identify exactly what is given and exactly
  what output format is asked for (integer? decimal? fraction? full sentence?).
- Do ALL computation in code. NEVER hardcode a number you calculated in your
  head - if the answer appears as a literal you did not copy from the task,
  that is a bug. Write code that computes it.
- Print exactly one line: print(answer).

STRATEGIES that often apply:
- Cipher (Caesar / ROT / shift): do NOT guess the shift. Write code that tries
  ALL 26 shifts and picks the most English-like result (score each shift by
  counting common words like THE, AND, IN, OF, IS, or by letter frequency).
  Print the full decrypted text, preserving the case of the ciphertext.
- Number base conversion: parse with int(digits, source_base) - get the source
  base right! Then convert to the target base with a divmod loop. Use
  lowercase letters for digit values above 9. Never convert by hand.
- Counting problems (total legs, items, occurrences): hardcode a dictionary of
  the facts, e.g. legs = {"sheep": 4, "cat": 4, "horse": 4, "dog": 4, "tiger": 4,
  "lion": 4, "elephant": 4, "giraffe": 4, "zebra": 4, "cow": 4, "pig": 4,
  "spider": 8, "insect": 6, "grasshopper": 6, "bee": 6, "ant": 6, "wasp": 6,
  "beetle": 6, "butterfly": 6, "mosquito": 6, "fly": 6, "praying mantis": 6,
  "lobster": 10, "crab": 10, "shrimp": 10, "chicken": 2, "duck": 2, "bird": 2,
  "human": 2, "monkey": 2, "kangaroo": 2}, then sum count * value over every
  item mentioned. IMPORTANT: animals with NO legs have 0 - jellyfish, octopus,
  squid, worm, snake, fish, slug, snail, starfish, sponge, coral, eel all have
  0 legs. If an animal is not in the dictionary, use its real-life leg count
  (do not assume 4). Match names flexibly (strip trailing 's'/'es' for plurals).
- Probability / combinatorics: use math.comb. P(at least k heads in n flips) =
  sum(math.comb(n, i) for i in range(k, n+1)) / 2**n. Print the EXACT value
  with full precision (e.g. print(fav/total) - do NOT round, do NOT use //,
  do NOT approximate). If a fraction is asked, print it like 3/8.
- String algorithms (e.g. minimum swaps to make a binary string alternating):
  think about the two possible target patterns ("0101..." and "1010...").
  Count mismatches m for each pattern; each swap fixes two mismatches, so the
  answer is min over valid patterns of m // 2. It is impossible (-1) when the
  count of 0s/1s cannot match either pattern (e.g. even length with unequal
  counts, or odd length where neither count equals n//2 or n - n//2).
- Algebra / logic word problems: translate each sentence into an equation as a
  comment, then solve in code (e.g. loop over candidate integers in a sensible
  range, or solve step by step). Use every given number exactly once.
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
        return None, "program printed nothing"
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
        "final answer in exactly the requested format. Compute everything "
        "in code - never hardcode a result you derived mentally."
    )
    ans, _ = run_program(task, env, extra=retry)
    if ans is not None:
        return ans
    # Fallback: ask the small model directly (for non-computational tasks).
    return env.small(task + "\n\nReply with only the final answer.",
                     temperature=0.0, max_tokens=400)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    def build_prompt(current, extra_feedback):
        wrong = [r for r in report["results"] if not r["correct"]][:4]
        cases = "\n\n".join(
            "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: "
            + str(r["got"]) for r in wrong
        )
        return (
            "You are an agent that improves itself. Your whole program is one Python file. "
            "Rewrite it so that solve() gets more tasks right.\n"
            "The next version of you will be tested on kinds of tasks you have not seen, "
            "so improve the general method.\n"
            "The current solve() asks a small model to write a Python program (with "
            "strategy hints for ciphers, base conversion, counting, probability and word "
            "problems), runs it with env.python, treats a crash as failure, retries once "
            "with the error fed back, and falls back to asking the small model directly. "
            "Keep that strength (never trust the small model's mental arithmetic), but fix "
            "whatever made tasks fail: wrong output format, program errors, bad code "
            "extraction, or tasks that need a different strategy.\n"
            "You may also change improve(), which writes the version after that. Keep both "
            "functions and their arguments. Limits per task: at most 3 env.small calls "
            "(400 tokens each), at most 6 env.python runs.\n\n"
            + env.doc
            + "\n\nYOUR CURRENT FILE:\n" + current
            + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n"
            + cases
            + (("\n\n" + extra_feedback) if extra_feedback else "")
            + "\n\nReply with the complete new file in one " + "`" * 3 + "python code block."
        )

    best = source
    best_score = report["score"]
    feedback = ""
    for _ in range(2):
        try:
            cand = extract(env.big(build_prompt(best, feedback)))
        except Exception:
            break
        if not cand:
            break
        try:
            t = env.trial(cand)
            s = t.get("score", 0)
        except Exception:
            s = -1
        if s > best_score:
            best, best_score = cand, s
            break
        # Candidate regressed: try once more with the trial feedback.
        feedback = "The previous candidate scored " + str(s) + " (current best " \
            + str(best_score) + "). Its trial results:\n" + "\n".join(
                "TASK: " + r.get("task", "")[:200] + "\nEXPECTED: " + str(r.get("expected"))
                + "\nGOT: " + str(r.get("got")) + ("\nERROR: " + str(r.get("error")) if r.get("error") else "")
                for r in t.get("results", [])[::-1] if not r.get("correct")
            ][:1200]
            ) if isinstance(t.get("results"), list) else ""
        if not feedback:
            break
    return best
