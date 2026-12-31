
"""Version 2. solve() generates robust Python programs with domain guidance (brute-force
counting, exact fractions, leg tables, Caesar brute force), retries codegen once,
then falls back to a direct answer."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def get_code(reply):
    """Pull Python code out of a model reply."""
    blocks = []
    if "```" in reply:
        for chunk in reply.split("```")[1::2]:
            c = chunk
            if c.startswith("python"): c = c[len("python"):]
            blocks.append(c)
    blocks.append(reply)
    for b in blocks:
        b = b.strip()
        if not b: continue
        try:
            compile(b, "task.py", "exec")
        except (SyntaxError, ValueError):
            continue
        return b
    return blocks[-1].strip() if blocks else reply.strip()


GUIDANCE = (
    "Rules for the script:\n"
    "- It must compute the answer itself; never hard-code a guess. Print ONLY the final answer on the last line.\n"
    "- Counting/probability (dice, coins, cards, draws): BRUTE FORCE with itertools.product over all outcomes; never use formulas from memory. "
    "If the answer should be a fraction, use fractions.Fraction and print the reduced fraction like 3/7. "
    "If the answer should be a decimal, print the exact decimal value.\n"
    "- Animal leg counts (unless the task says otherwise): insects (butterfly, ant, bee, wasp, fly, firefly, beetle, moth) 6; "
    "arachnids (spider, scorpion, tick, mite) 8; mammals (cow, sheep, dog, cat, horse, pig, mouse) 4; birds 2; "
    "starfish/starfish-like 5; worms, snails, snakes, fish, jellyfish, flatworms, octopus 0.\n"
    "- Word/list tasks (reverse, sort, dedupe): parse the list, transform, and print in the exact format requested "
    "(e.g. 'comma-separated with a space after the comma' means join with ', ').\n"
    "- Caesar/substitution ciphers: for Caesar, try all 26 shifts and pick the shift whose text looks most like English "
    "(score by counting common English words: the, and, to, of, a, in, is, it, on, for, with). Print the decrypted text.\n"
    "- Base conversions, arithmetic, dates, combinatorics: compute exactly (use int(x, base), math.comb, etc.).\n"
    "- Standard library only; no input(); no randomness."
)


def solve(task, env):
    """Answer one task: generate a program, run it, retry, then fall back to direct answer."""
    code_prompt = (
        "Task: " + task + "\n\n" + GUIDANCE +
        "\n\nWrite a complete Python 3 program that solves this task and prints the final answer. "
        "Reply with the code in a ```python block, nothing else."
    )

    last_stdout = ""
    for attempt in range(2):
        reply = env.small(code_prompt if attempt == 0 else
                          "Output ONLY Python code, no prose, no markdown fences, for this task:\n" + task,
                          temperature=0.0)
        code = get_code(reply)
        try:
            result = env.python(code)
        except Exception:
            result = {"stdout": "", "stderr": "crashed"}
        if not result.get("stderr") and result.get("stdout", "").strip():
            return result["stdout"].strip()
        last_stdout = result.get("stdout", "")

    # Fallback: ask the small model directly.
    reply = env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0)
    text = reply.strip()
    # If the direct reply is a fenced code block, prefer its contents.
    if "```" in text:
        text = get_code(text)
    return text if text else last_stdout.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method, not just the listed cases.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments. Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy notes: solve() should keep generating and executing Python via env.python, "
        "but make the code-generation prompt stronger: demand brute-force enumeration for probability "
        "instead of memorized formulas, exact Fraction output when a fraction is expected, a correct "
        "animal leg-count table, and brute-force Caesar shifting with English scoring. Also make code "
        "extraction robust to missing or bare code fences, retry codegen once if the script errors or "
        "prints nothing, and only then fall back to asking the small model directly.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
