
"""Version 2: solve() uses local heuristics for common task families, then
delegates to Python programs written by the small model, with retries and a
direct-answer fallback. Answer extraction is stricter about format."""

import re

FENCE = "`" * 3

LEGS = {
    "lion": 4, "tiger": 4, "bear": 4, "wolf": 4, "fox": 4, "dog": 4,
    "cat": 4, "cow": 4, "bull": 4, "sheep": 4, "goat": 4, "horse": 4,
    "giraffe": 4, "zebra": 4, "deer": 4, "elephant": 4, "pig": 4,
    "mouse": 4, "rat": 4, "rabbit": 4, "hare": 4, "kangaroo": 4,
    "monkey": 4, "ape": 4, "chimp": 4, "chimpanzee": 4, "gorilla": 4,
    "frog": 4, "toad": 4, "turtle": 4, "tortoise": 4, "lizard": 4,
    "crocodile": 4, "alligator": 4, "penguin": 2, "chicken": 2,
    "hen": 2, "rooster": 2, "duck": 2, "goose": 2, "bird": 2,
    "owl": 2, "eagle": 2, "hawk": 2, "human": 2, "person": 2,
    "man": 2, "woman": 2, "child": 2, "ostrich": 2, "emu": 2,
    "insect": 6, "ant": 6, "bee": 6, "wasp": 6, "fly": 6,
    "beetle": 6, "butterfly": 6, "moth": 6, "grasshopper": 6,
    "cricket": 6, "cockroach": 6, "termite": 6, "mosquito": 6,
    "dragonfly": 6, "praying mantis": 6, "mantis": 6, "ladybug": 6,
    "spider": 8, "scorpion": 8, "tick": 8, "mite": 8,
    "lobster": 10, "crab": 10, "shrimp": 10, "crayfish": 10,
    "octopus": 8, "slug": 0, "sea slug": 0, "snail": 0,
    "worm": 0, "snake": 0, "fish": 0, "whale": 0, "dolphin": 0,
    "shark": 0, "seal": 0, "jellyfish": 0, "starfish": 0,
    "clam": 0, "oyster": 0, "squid": 0, "centipede": 100,
}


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


def _legs_word(w):
    w = w.strip().lower().strip(",.")
    if w in LEGS: return LEGS[w]
    # crude singularisation
    for cand in (w[:-1] if w.endswith("s") else "",
                 w[:-2] if w.endswith("es") else "",
                 w[:-2] + "y" if w.endswith("ies") else "",
                 w[:-1] if w.endswith("ss") else ""):
        if cand and cand in LEGS: return LEGS[cand]
    return None


def _local(task):
    """Heuristics for a few common, well-specified task families. Return None if unsure."""
    t = task.strip()
    tl = t.lower()

    # Reverse a list of words.
    m = re.search(r"reverse (?:this|the) list of words\s*:?\s*(.+)", tl)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        if len(words) >= 2:
            return ", ".join(reversed(words))

    # Count a letter in a quoted text.
    m = re.search(r'letter\s+"([a-z])"', tl)
    if m and ("appear" in tl or "how many times" in tl):
        q = re.search(r'"([^"]+)"\s*$', t)
        if q:
            return str(q.group(1).count(m.group(1)))

    # Base conversion.
    m = re.search(r"convert the base-(\d+) number ([0-9a-z]+) to base-(\d+)", tl)
    if m:
        b1, num, b2 = int(m.group(1)), m.group(2), int(m.group(3))
        try:
            n = int(num, b1)
        except ValueError:
            return None
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        if n == 0: return "0"
        out = ""
        while n:
            out = digits[n % b2] + out
            n //= b2
        return out

    # Popcount.
    m = re.search(r"1 bits.*?number (\d+)", tl)
    if m:
        return str(bin(int(m.group(1))).count("1"))

    # Total legs of a list of animals.
    if "legs" in tl and ("in total" in tl or "how many legs" in tl):
        total = 0
        found = False
        for chunk in re.findall(r"(\d+)\s+([a-z ]+?)(?=[,\s?]|$)", tl):
            n = int(chunk[0])
            name = chunk[1].strip()
            v = _legs_word(name)
            if v is None:
                v = _legs_word(name.split()[-1])
            if v is None: return None
            total += n * v
            found = True
        if found:
            return str(total)
    return None


def _clean(text):
    """Trim a model reply down to a bare answer string."""
    text = text.strip()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return ""
    for l in reversed(lines):
        if len(l) <= 120 and not l.endswith(":"):
            l = re.sub(r"^(the )?(final )?answer( is)?[:\s]+", "", l, flags=re.I).strip()
            return l.strip(" .\"'")
    return lines[-1].strip(" .\"'")


def _run_code(code):
    result = env.python(code)
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    if out:
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        return lines[-1].strip()
    raise RuntimeError(err or "no output")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 0: cheap local heuristics for known task families.
    try:
        ans = _local(task)
        if ans is not None:
            return ans
    except Exception:
        pass

    # Strategy 1: have the small model write a Python program that computes the answer.
    prog_prompt = (
        "Write a short Python program (standard library only) that solves this task "
        "and prints ONLY the final answer with print(), in exactly the format the task "
        "asks for (no units, no labels, no explanation). Read the task very carefully: "
        "note any required answer format such as a reduced fraction, a comma-separated "
        "list, lowercase letters for digits above 9 in base conversion, or no units.\n\n"
        "TASK: " + task + "\n\n"
        "Reply with only the program in one " + FENCE + "python code block."
    )
    last_err = ""
    for attempt in range(2):
        reply = env.small(prog_prompt, temperature=0.0 if attempt == 0 else 0.4, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        code = parts[0].split(FENCE, 1)[0] if parts else None
        if not code:
            continue
        try:
            return _run_code(code)
        except Exception as e:
            last_err = str(e)[:300]
            prog_prompt = (
                "Write a short Python program (standard library only) that solves this task "
                "and prints ONLY the final answer with print(), in exactly the format the "
                "task asks for. No input(), no arguments, no explanation.\n\n"
                "TASK: " + task + "\n\n"
                "A previous attempt failed. Its error was:\n" + last_err +
                "\n\nReply with only the fixed program in one " + FENCE + "python code block."
            )
    # Strategy 2: ask the small model directly for the answer.
    try:
        reply = env.small(
            task + "\n\nReply with only the final answer, nothing else. "
            "Follow exactly the answer format the task requests.",
            max_tokens=400)
        return _clean(reply)
    except Exception:
        return last_err or "unable to answer"


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    right = [r for r in report["results"] if r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r["got"] or ("ERROR: " + str(r.get("error")))) for r in wrong)
    okcases = "\n".join("TASK: " + r["task"][:120] for r in right)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method, not just these cases.\n"
        "Constraints solve() must respect: at most 3 env.small calls per task (each max 400 tokens), at most 6 env.python runs per task.\n"
        "Current best strategy: local heuristics for common task families (list reversal, letter counting, base conversion, popcount, counting animal legs), then have env.small write a Python program that computes the answer, run it with env.python, retry on failure, fall back to asking env.small directly. Consider when to skip the program and answer directly (e.g. plain wording questions), and how to extract the answer reliably.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nTASKS THAT PASSED:\n" + okcases
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
