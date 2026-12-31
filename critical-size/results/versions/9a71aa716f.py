
"""Version 3: adds built-in exact solvers for common task shapes (word
reversal, leg counting), a much stronger code-generation prompt (enumerate
the sample space; print probabilities as terminating decimals, else reduced
fractions), and a sharper direct-answer prompt that answers the question
actually asked."""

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


# ---------------------------------------------------------------- built-ins

_LEGS = {
    "jellyfish": 0, "jellyfishes": 0, "leech": 0, "leeches": 0, "worm": 0,
    "snake": 0, "snakes": 0, "fish": 0, "fishes": 0, "snail": 0,
    "bird": 2, "birds": 2, "chicken": 2, "chickens": 2, "duck": 2,
    "human": 2, "humans": 2, "person": 2, "people": 2, "penguin": 2,
    "sheep": 4, "lion": 4, "lions": 4, "cat": 4, "cats": 4, "dog": 4,
    "dogs": 4, "horse": 4, "horses": 4, "cow": 4, "cows": 4, "pig": 4,
    "goat": 4, "deer": 4, "mouse": 4, "mice": 4, "rabbit": 4, "fox": 4,
    "wolf": 4, "bear": 4, "elephant": 4, "tiger": 4, "zebra": 4,
    "giraffe": 4, "hamster": 4, "frog": 4, "toad": 4, "turtle": 4,
    "insect": 6, "insects": 6, "grasshopper": 6, "grasshoppers": 6,
    "ant": 6, "ants": 6, "bee": 6, "bees": 6, "beetle": 6, "fly": 6,
    "butterfly": 6, "butterflies": 6, "dragonfly": 6, "wasp": 6,
    "spider": 8, "spiders": 8, "octopus": 8, "octopuses": 8,
    "lobster": 10, "lobsters": 10, "crab": 10, "crabs": 10,
    "shrimp": 10, "scorpion": 8, "scorpions": 8, "centipede": 100,
}


def _builtin(task):
    """Solve a few common task shapes exactly, in pure Python. Return None if not applicable."""
    low = task.lower()

    # Spell a word backward.
    import re
    m = re.search(r"backward[s]?\s*(?:\([^)]*\))?\s*:?\s*([A-Za-z]+)\s*$", task.strip())
    if "backward" in low and m:
        return m.group(1)[::-1]
    m2 = re.search(r"[\"']([A-Za-z]+)[\"']", task)
    if "backward" in low and m2:
        return m2.group(1)[::-1]

    # Count legs of a list of animals with counts.
    if "leg" in low and ("how many" in low or "total" in low):
        total = 0
        found = False
        for num, animal in re.findall(r"(\d+)\s+([a-z]+)", low):
            if animal in _LEGS:
                total += int(num) * _LEGS[animal]
                found = True
            else:
                sing = animal[:-1] if animal.endswith("s") else animal
                if sing in _LEGS:
                    total += int(num) * _LEGS[sing]
                    found = True
                elif animal not in ("legs", "total", "there"):
                    return None  # unknown animal: don't guess
        if found:
            return str(total)
    return None


# ------------------------------------------------------------- small model

def _looks_computational(task):
    words = task.lower()
    if any(ch.isdigit() for ch in task):
        return True
    keywords = ("how many", "how much", "count", "total", "number of",
                "minimum", "maximum", "sum", "calculate", "compute",
                "difference", "average", "probability", "odds", "convert",
                "swaps", "legs", "base", "fraction", "spell", "backward")
    return any(k in words for k in keywords)


def _extract_code(reply):
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    elif FENCE in reply:
        code = reply.split(FENCE, 2)[1]
    else:
        code = reply
    return code.strip()


def _clean_answer(ans):
    ans = ans.strip().strip('"').strip("'").strip()
    ans = ans.rstrip(".").strip()
    return ans


def _run_code(task, env, hint=""):
    """Ask the small model to write a program that computes the answer, run it."""
    prompt = (
        "Write a short Python 3 program (standard library only) that COMPUTES the "
        "answer to the task below and prints ONLY the final answer with one print().\n"
        "Rules:\n"
        "- The program must actually calculate the answer (enumerate, simulate, or "
        "search over all possibilities). Do NOT hard-code the final answer.\n"
        "- No input(), no explanation. Hard-code the task's data as literals.\n"
        "- For probability questions, enumerate the ENTIRE sample space (e.g. with "
        "itertools.product over every outcome) and count favourable cases. Print the "
        "probability as a decimal with up to 8 digits if its decimal expansion "
        "terminates (e.g. 0.0625); otherwise print it as a reduced fraction like 3/7.\n"
        "- If the answer is a count or number, print just the number.\n"
        "- If the answer is a word or phrase, print just that word or phrase.\n"
        + (hint + "\n" if hint else "")
        + "\nTASK: " + task + "\n\n"
        "Reply with only one ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    if not code:
        return None
    try:
        result = env.python(code)
    except Exception:
        return None
    out = (result.get("stdout") or "").strip()
    if not out:
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def _direct(task, env):
    """Ask the small model to reason then state a final answer."""
    prompt = (
        "Solve this task. Answer exactly the question that is asked, in the exact "
        "form the task requests (if it says respond with only a word, give one "
        "word; if it asks for a number, give just the number).\n"
        "Think it through briefly, then give the final answer on the last line "
        "in the exact form:\n"
        "FINAL ANSWER: <answer>\n"
        "The final answer must be very short (a number, a word, or a few words).\n\n"
        "TASK: " + task
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    for line in reversed(lines):
        low = line.lower()
        if low.startswith("final answer:"):
            ans = line.split(":", 1)[1].strip()
            if ans:
                return ans
        if low.startswith("answer:"):
            ans = line.split(":", 1)[1].strip()
            if ans:
                return ans
    if lines:
        return lines[-1]
    return reply.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    answer = _builtin(task)
    if answer is not None:
        return _clean_answer(str(answer))

    if _looks_computational(task):
        answer = _run_code(task, env)
        if answer is None:
            answer = _direct(task, env)
        if answer is None:
            answer = _run_code(
                task,
                env,
                "Hint: brute-force every possibility with nested loops or "
                "itertools; verify small cases by hand first.",
            )
    else:
        answer = _direct(task, env)
        if not answer:
            answer = _run_code(task, env)
    if answer is None:
        answer = ""
    return _clean_answer(answer)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] +
        "\nGOT: " + str(r.get("got")) +
        ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Useful constraints: solve() may call env.small at most 3 times per task "
        "(max 400 tokens each) and env.python at most 6 times per task.\n"
        "A good general strategy, in order:\n"
        "1. Solve common task shapes exactly in pure Python inside solve() itself, "
        "with no model call at all: spelling a word backward, counting legs of a "
        "list of animals with counts (keep a leg-count dictionary), and similar "
        "pattern-matched tasks. Fall back to the model if the pattern half-matches.\n"
        "2. For computational tasks, have the small model write a Python program "
        "that genuinely computes (enumerates/simulates) the answer and run it with "
        "env.python. Insist probabilities are computed by enumerating the full "
        "sample space and printed as a terminating decimal (e.g. 0.0625) when "
        "possible, else a reduced fraction.\n"
        "3. Fall back to a direct-answer prompt with a clear 'FINAL ANSWER:' "
        "marker; instruct it to answer exactly the question asked in the exact "
        "requested form (e.g. one word for a relationship question).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
