
"""Version 2: Robust task solver using the small model to write Python programs.
Key improvements:
- Strong prompting that forces exact arithmetic (fractions.Fraction), combinatorics,
  and a knowledge base for common facts (animal legs, etc.).
- Robust code extraction from the small model's reply.
- A few direct shortcuts for very common task shapes.
"""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # maybe no language tag
        parts = reply.split(FENCE)[1:]
    if not parts:
        raise ValueError("no file in the reply")
    # widest block
    wide = (FENCE + "python").join(parts)
    wide = wide.rsplit(FENCE, 1)[0] if FENCE in wide else wide
    blocks = [wide] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_code(text):
    """Pull out the first python code block (or the whole text) from a model reply."""
    if not text:
        return ""
    # prefer ```python ... ```
    if "```python" in text:
        seg = text.split("```python", 1)[1]
        if "```" in seg:
            return seg.split("```", 1)[0]
        return seg
    if "```" in text:
        seg = text.split("```", 1)[1]
        if "```" in seg:
            return seg.split("```", 1)[0]
        return seg
    return text


def _run(env, code, stdin=""):
    """Run code, return stripped stdout or None."""
    try:
        res = env.python(code, stdin=stdin)
    except Exception:
        return None
    out = res.get("stdout", "")
    if out is None:
        return None
    out = out.strip()
    return out if out else None


def _ask_code(env, task, extra=""):
    """Ask the small model to write a Python program for the task."""
    prompt = (
        "You are an expert programmer. Solve the task below by writing ONE short Python program.\n"
        "Rules for your program:\n"
        "- It must use only the Python standard library (math, fractions, itertools, random, re, collections, etc.).\n"
        "- It must print ONLY the final answer on the last line, nothing else. No explanation, no labels.\n"
        "- For probabilities or odds, use exact fractions via fractions.Fraction and print the reduced fraction 'a/b' "
        "(or just the integer if it is whole). Do NOT print a decimal unless the task clearly asks for a decimal.\n"
        "- For counting problems, count exactly (use loops, itertools, or combinatorics); do not guess.\n"
        "- For word problems, reason carefully about every entity mentioned.\n"
        "- Use a knowledge base for common facts when needed (e.g. animal leg counts: human=2, cow=4, dog=4, cat=4, "
        "horse=4, pig=4, sheep=4, goat=4, chicken=2, duck=2, bird=2, fly=6, firefly=6, wasp=6, bee=6, ant=6, "
        "spider=8, crab=8, lobster=8, snail=0, fish=0, worm=0, snake=0, eagle=2, penguin=2, bat=4, elephant=4, "
        "rabbit=4, hamster=4, mouse=4, rat=4, fox=4, wolf=4, bear=4, lion=4, tiger=4, zebra=4, giraffe=4, "
        "rhino=4, hippo=4, camel=4, llama=4, alpaca=4, deer=4, antelope=4, kangaroo=2, koala=4, squirrel=4, "
        "porcupine=4, beaver=4, otter=4, seal=0, whale=0, shark=0, octopus=8, squid=8, shrimp=10, lobster=10, "
        "crayfish=10, scorpion=8, centipede=many, millipede=many, butterfly=6, moth=6, beetle=6, termite=6, "
        "cicada=6, dragonfly=6, mosquito=6, hornet=6, bumblebee=6, honeybee=6, ladybug=6, aphid=6, flea=6).\n"
        "- If the task mentions 'at least' or 'or higher' or 'or more', handle the inequality correctly.\n"
        + (extra if extra else "")
        + "\n\nTask:\n" + task
        + "\n\nWrite only the Python program (no prose). Start with ```python if you like, but the code must be runnable."
    )
    code = _extract_code(env.small(prompt, max_tokens=400))
    return _run(env, code)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    import re

    t = task.strip()
    tl = t.lower()

    # ---- Shortcut 1: pure arithmetic / expression evaluation ----
    # If the whole task is basically an expression, evaluate it.
    expr = None
    m = re.search(r"\((?:\([^()]*\)|[^()])+\)", t)
    if m:
        expr = m.group(0)
    if expr is None and re.search(r"^[0-9xXa-fA-F\s+\-*/%().]+$", t):
        expr = t
    if expr:
        # try to evaluate, handling hex
        try:
            e = expr
            # hex -> int
            e = re.sub(r"0[xX][0-9a-fA-F]+", lambda mm: str(int(mm.group(0), 16)), e)
            e = re.sub(r"\b[0-9a-fA-F]+[xX][0-9a-fA-F]+\b", lambda mm: str(int(mm.group(0).replace("x", "x").replace("X", "x"), 16)), e)
            val = eval(e, {"__builtins__": {}}, {})
            # decide format: if original had hex tokens, print hex
            if re.search(r"0[xX]", expr) or re.search(r"\b[0-9a-fA-F]+[xX]", expr):
                if isinstance(val, int):
                    return hex(val)
            if isinstance(val, float) and val.is_integer():
                return str(int(val))
            return str(val)
        except Exception:
            pass

    # ---- Shortcut 2: animal legs ----
    if "legs" in tl and ("animal" in tl or "firefly" in tl or "cow" in tl or "wasp" in tl or "bee" in tl):
        LEGS = {
            "human": 2, "person": 2, "man": 2, "woman": 2, "boy": 2, "girl": 2,
            "cow": 4, "bull": 4, "ox": 4, "dog": 4, "cat": 4, "horse": 4, "pony": 4,
            "pig": 4, "sheep": 4, "goat": 4, "chicken": 2, "duck": 2, "goose": 2,
            "turkey": 2, "bird": 2, "eagle": 2, "penguin": 2, "sparrow": 2, "robin": 2,
            "fly": 6, "firefly": 6, "wasp": 6, "bee": 6, "ant": 6, "termite": 6,
            "cicada": 6, "dragonfly": 6, "mosquito": 6, "hornet": 6, "bumblebee": 6,
            "honeybee": 6, "ladybug": 6, "aphid": 6, "flea": 6, "butterfly": 6,
            "moth": 6, "beetle": 6, "spider": 8, "crab": 8, "scorpion": 8,
            "lobster": 10, "shrimp": 10, "crayfish": 10, "snail": 0, "fish": 0,
            "worm": 0, "snake": 0, "eel": 0, "seal": 0, "whale": 0, "shark": 0,
            "octopus": 8, "squid": 8, "bat": 4, "elephant": 4, "rabbit": 4,
            "hamster": 4, "mouse": 4, "rat": 4, "fox": 4, "wolf": 4, "bear": 4,
            "lion": 4, "tiger": 4, "zebra": 4, "giraffe": 4, "rhino": 4, "hippo": 4,
            "camel": 4, "llama": 4, "alpaca": 4, "deer": 4, "antelope": 4,
            "kangaroo": 2, "koala": 4, "squirrel": 4, "porcupine": 4, "beaver": 4,
            "otter": 4, "dolphin": 0, "frog": 4, "toad": 4, "lizard": 4, "gecko": 4,
            "turtle": 4, "tortoise": 4, "crocodile": 4, "alligator": 4, "croc": 4,
        }
        total = 0
        found = False
        # find "N <animal>" patterns
        for nm in re.finditer(r"(\d+)\s+([a-zA-Z]+)", t):
            n = int(nm.group(1))
            animal = nm.group(2).lower().rstrip("s")  # strip trailing s (plural)
            # also try with s
            a2 = nm.group(2).lower()
            if animal in LEGS:
                total += n * LEGS[animal]
                found = True
            elif a2 in LEGS:
                total += n * LEGS[a2]
                found = True
            else:
                # try singular forms
                for k in (animal, a2, animal.rstrip("s"), a2.rstrip("s")):
                    if k in LEGS:
                        total += n * LEGS[k]
                        found = True
                        break
        if found:
            return str(total)

    # ---- Shortcut 3: Caesar cipher ----
    if "caesar" in tl:
        # find the cipher text (the quoted or 'text:' part)
        cipher = None
        m = re.search(r'["\']([A-Za-z ]+)["\']', t)
        if m:
            cipher = m.group(1)
        else:
            m = re.search(r"cipher\s+text\s*[:\-]?\s*([A-Za-z ]+)", t, re.IGNORECASE)
            if m:
                cipher = m.group(1)
        if cipher is None:
            m = re.search(r"([A-Z]{3,})\s*(?:\n|$)", t)
            if m:
                cipher = m.group(1)
        if cipher:
            # try all shifts, score by common english letters/words
            best = None
            best_score = -1
            common_words = ["the", "and", "you", "are", "for", "not", "this", "that", "with", "have", "will", "your", "from", "they", "what", "when", "where", "which", "who", "how", "all", "but", "can", "her", "his", "its", "our", "out", "she", "was", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
            for shift in range(26):
                dec = ""
                for c in cipher:
                    if c.isupper():
                        dec += chr((ord(c) - ord('A') - shift) % 26 + ord('A'))
                    elif c.islower():
                        dec += chr((ord(c) - ord('a') - shift) % 26 + ord('a'))
                    else:
                        dec += c
                # score
                words = re.findall(r"[a-z]+", dec.lower())
                score = 0
                for w in words:
                    if w in common_words:
                        score += 10
                # also reward common letters
                for ch in "etaoinshrdlucmfwypvbgkqjxz":
                    score += dec.lower().count(ch) / (len(dec) + 1) * 5
                if score > best_score:
                    best_score = score
                    best = dec
            # normalize case to match cipher
            if cipher and cipher[0].isupper():
                return best.upper() if best.isupper() else best
            return best

    # ---- General: ask the small model to write a Python program ----
    # Add task-specific hints for known problem families to improve accuracy.
    extra = ""
    if "probability" in tl or "odds" in tl or "chance" in tl or "coin" in tl or "dice" in tl or "die" in tl:
        extra = (
            "- This is a probability/odds problem. Use exact counting: enumerate all equally-likely outcomes "
            "with itertools.product or use combinations/permutations, count favorable outcomes, and form "
            "fractions.Fraction(favorable, total). Reduce it. Print 'a/b' (or the integer if whole). "
            "Be careful with 'at least', 'or higher', 'or more', 'exactly'.\n"
            "- If the answer is a clean value like 0.5, still print the reduced fraction 1/2 unless a decimal is requested.\n"
        )
    elif "friend" in tl or "friends" in tl:
        extra = (
            "- This is a logic/social-graph problem. Carefully list who is friends with whom. "
            "Remember that 'A is friends with B' is mutual. Count the EXACT set asked for (e.g. female friends of a specific person), "
            "including the person's own gender-appropriate connections. Do not forget that a person can be a friend of someone "
            "even if that person is the subject. Re-read the question to see exactly whose friends are being counted.\n"
        )
    elif "leg" in tl:
        extra = "- Count legs using the animal leg knowledge base. Sum over every animal listed.\n"

    ans = _ask_code(env, t, extra)
    if ans is not None:
        return ans

    # ---- Fallback: ask small model directly for the answer ----
    try:
        direct = env.small(t + "\n\nReply with ONLY the final answer, no explanation.", max_tokens=200)
        if direct and direct.strip():
            return direct.strip()
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Focus on: exact arithmetic (fractions), careful counting, knowledge bases for common facts, and robust code extraction.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
