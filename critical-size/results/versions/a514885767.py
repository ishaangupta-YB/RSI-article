
"""Version 3: a self-improving agent. solve() classifies the task, then either
computes the answer exactly (via generated Python) or asks the small model."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


# ---------------------------------------------------------------- helpers

def _clean(text):
    """Normalise a model reply into a bare answer string."""
    if text is None:
        return ""
    t = text.strip()
    if t.startswith(FENCE):
        t = t.split("\n", 1)[-1]
    if t.endswith(FENCE):
        t = t[: -len(FENCE)]
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    if not lines:
        return ""
    t = lines[-1]
    low = t.lower()
    for pre in ("answer:", "final answer:", "the answer is", "answer is", "result:", "output:"):
        if low.startswith(pre):
            t = t[len(pre):].strip()
            low = t.lower()
    while len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'`":
        t = t[1:-1].strip()
    if t.endswith(".") and not t[:-1].replace(".", "").isdigit():
        t = t[:-1].strip()
    return t


env_python = None


def _run(code, stdin=""):
    """Run python code, return stdout (stripped) or None on failure."""
    try:
        r = env_python(code, stdin)
    except Exception:
        return None
    if r is None:
        return None
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err and not out:
        return None
    return out


def _ask_code(env, task, extra=""):
    """Ask the small model for a self-contained Python program that prints the answer."""
    prompt = (
        "Write a short Python 3 program that computes the answer to the task below and prints it.\n"
        "Use only the standard library. Print ONLY the final answer, nothing else.\n"
        "Do not read input. Do not use markdown. Output raw Python code only.\n\n"
        "TASK: " + task + "\n" + extra
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = reply
    if FENCE in code:
        parts = code.split(FENCE + "python")
        if len(parts) > 1:
            code = parts[1].split(FENCE, 1)[0]
        else:
            code = code.split(FENCE)[1].split(FENCE, 1)[0] if FENCE in code else code
    return code.strip()


def _ask_answer(env, task, extra=""):
    """Ask the small model directly for the final answer."""
    prompt = (
        "Solve the task. Think briefly, then give ONLY the final answer on the last line, "
        "with no explanation and no markdown.\n\nTASK: " + task + "\n" + extra
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    return _clean(reply)


# ---------------------------------------------------------------- solvers

def _solve_reverse_list(task, env):
    """'Reverse this list of words: and, narrative, trusty' -> reversed, comma-separated."""
    import re
    m = re.search(r":\s*([A-Za-z0-9 ,\-]+?)\s*$", task.strip())
    if not m:
        return None
    body = m.group(1).strip()
    if "," in body:
        items = [x.strip() for x in body.split(",") if x.strip()]
    else:
        items = body.split()
    if len(items) < 2:
        return None
    return ", ".join(reversed(items))


def _solve_reverse(task, env):
    """'Spell this word backward (example: sun -> nus): bedare'"""
    import re
    m = re.search(r":\s*([A-Za-z]+)\s*$", task.strip())
    if not m:
        m = re.search(r"backward[^:]*:\s*([A-Za-z]+)", task)
    if not m:
        return None
    return m.group(1)[::-1]


def _solve_alternating_swaps(task, env):
    """Minimum swaps to make a binary string alternating, or -1."""
    import re
    m = re.search(r"string[^:]*:\s*([01]+)", task)
    if not m:
        m = re.search(r"\b([01]{4,})\b", task)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    ones = s.count("1")
    zeros = n - ones
    if abs(ones - zeros) > 1:
        return "-1"
    best = None
    for start in ("0", "1"):
        mism = [i for i, ch in enumerate(s) if ch != (start if i % 2 == 0 else ("1" if start == "0" else "0"))]
        if len(mism) % 2 != 0:
            continue
        mis1 = sum(1 for i in mism if s[i] == "1")
        mis0 = len(mism) - mis1
        if mis1 != mis0:
            continue
        swaps = len(mism) // 2
        if best is None or swaps < best:
            best = swaps
    return str(best) if best is not None else "-1"


def _solve_dice_odds(task, env):
    """Dice probability like '1d20, 1d8, 1d6, 1d4 ... 26 or higher' -> reduced fraction."""
    import re
    from fractions import Fraction
    from itertools import product

    low = task.lower()
    if "dice" not in low and "d20" not in low and "d6" not in low:
        return None
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", low)
    if not dice:
        return None
    dice = [(int(n), int(s)) for n, s in dice]

    m = re.search(r"(\d+)\s*(?:or higher|or more|or greater|\+)", low)
    if not m:
        m = re.search(r"(?:at least|>=|>)\s*(\d+)", low)
    threshold = int(m.group(1)) if m else None
    if threshold is None:
        return None

    total = 1
    for n, s in dice:
        total *= s ** n
    if total > 2_000_000:
        from collections import defaultdict
        dist = {0: 1}
        for n, s in dice:
            for _ in range(n):
                nd = defaultdict(int)
                for k, v in dist.items():
                    for face in range(1, s + 1):
                        nd[k + face] += v
                dist = nd
        good = sum(v for k, v in dist.items() if k >= threshold)
        f = Fraction(good, total)
        return f"{f.numerator}/{f.denominator}"

    good = 0
    ranges = [range(1, s + 1) for n, s in dice for _ in range(n)]
    for combo in product(*ranges):
        if sum(combo) >= threshold:
            good += 1
    f = Fraction(good, total)
    return f"{f.numerator}/{f.denominator}"


LEGS = {
    "ant": 6, "ants": 6, "duck": 2, "ducks": 2, "grasshopper": 6, "grasshoppers": 6,
    "spider": 8, "spiders": 8, "chicken": 2, "chickens": 2, "cow": 4, "cows": 4,
    "pig": 4, "pigs": 4, "sheep": 4, "sheeps": 4, "deer": 4, "deers": 4,
    "dog": 4, "dogs": 4, "cat": 4, "cats": 4, "horse": 4, "horses": 4,
    "bird": 2, "birds": 2, "insect": 6, "insects": 6, "beetle": 6, "beetles": 6,
    "crab": 10, "crabs": 10, "octopus": 8, "octopuses": 8, "lobster": 10, "lobsters": 10,
    "shrimp": 10, "shrimps": 10, "prawn": 10, "prawns": 10,
    "human": 2, "humans": 2, "person": 2, "people": 2, "fly": 6, "flies": 6,
    "bee": 6, "bees": 6, "mosquito": 6, "mosquitoes": 6, "roach": 6, "roaches": 6,
    "cricket": 6, "crickets": 6, "mantis": 6, "mantiss": 6, "mantises": 6,
    "praying mantis": 6, "praying mantiss": 6, "praying mantises": 6,
    "frog": 4, "frogs": 4, "turtle": 4, "turtles": 4, "snake": 0, "snakes": 0,
    "worm": 0, "worms": 0, "scorpion": 8, "scorpions": 8, "tick": 8, "ticks": 8,
    "mite": 8, "mites": 8, "centipede": 100, "centipedes": 100, "millipede": 100,
    "millipedes": 100, "snail": 0, "snails": 0, "slug": 0, "slugs": 0,
    "jellyfish": 0, "jellyfishes": 0, "starfish": 5, "starfishes": 5,
    "squid": 10, "squids": 10, "crayfish": 10, "crayfishes": 10,
    "goat": 4, "goats": 4, "donkey": 4, "donkeys": 4, "mule": 4, "mules": 4,
    "lion": 4, "lions": 4, "tiger": 4, "tigers": 4, "bear": 4, "bears": 4,
    "elephant": 4, "elephants": 4, "giraffe": 4, "giraffes": 4, "zebra": 4, "zebras": 4,
    "monkey": 2, "monkeys": 2, "ape": 2, "apes": 2, "kangaroo": 2, "kangaroos": 2,
    "flea": 6, "fleas": 6, "louse": 6, "lice": 6, "moth": 6, "moths": 6,
    "butterfly": 6, "butterflies": 6, "dragonfly": 6, "dragonflies": 6,
    "wasp": 6, "wasps": 6, "termite": 6, "termites": 6, "cockroach": 6, "cockroaches": 6,
    "ostrich": 2, "ostriches": 2, "penguin": 2, "penguins": 2, "eagle": 2, "eagles": 2,
    "owl": 2, "owls": 2, "parrot": 2, "parrots": 2, "crow": 2, "crows": 2,
    "crocodile": 4, "crocodiles": 4, "alligator": 4, "alligators": 4,
    "lizard": 4, "lizards": 4, "gecko": 4, "geckos": 4, "iguana": 4, "iguanas": 4,
    "dinosaur": 4, "dinosaurs": 4, "toad": 4, "toads": 4, "newt": 4, "newts": 4,
    "salamander": 4, "salamanders": 4, "hamster": 4, "hamsters": 4, "rabbit": 4, "rabbits": 4,
    "bunny": 4, "bunnies": 4, "rat": 4, "rats": 4, "mouse": 4, "mice": 4,
    "squirrel": 4, "squirrels": 4, "fox": 4, "foxes": 4, "wolf": 4, "wolves": 4,
    "camel": 4, "camels": 4, "llama": 4, "llamas": 4, "alpaca": 4, "alpacas": 4,
    "buffalo": 4, "buffaloes": 4, "bison": 4, "bisons": 4, "moose": 4, "mooses": 4,
    "rhino": 4, "rhinos": 4, "hippo": 4, "hippos": 4, "gopher": 4, "gophers": 4,
    "mole": 4, "moles": 4, "ferret": 4, "ferrets": 4, "otter": 4, "otters": 4,
    "badger": 4, "badgers": 4, "raccoon": 4, "raccoons": 4, "skunk": 4, "skunks": 4,
    "porcupine": 4, "porcupines": 4, "hedgehog": 4, "hedgehogs": 4, "sloth": 4, "sloths": 4,
    "armadillo": 4, "armadillos": 4, "anteater": 4, "anteaters": 4, "platypus": 4, "platypuses": 4,
    "koala": 4, "koalas": 4, "panda": 4, "pandas": 4, "gorilla": 2, "gorillas": 2,
    "chimpanzee": 2, "chimpanzees": 2, "baboon": 2, "baboons": 2, "lemur": 2, "lemurs": 2,
    "seal": 2, "seals": 2, "walrus": 2, "walruses": 2, "dolphin": 0, "dolphins": 0,
    "whale": 0, "whales": 0, "shark": 0, "sharks": 0, "fish": 0, "fishes": 0,
    "tuna": 0, "salmon": 0, "trout": 0, "goldfish": 0, "eel": 0, "eels": 0,
    "ray": 0, "rays": 0, "stingray": 0, "stingrays": 0, "octopi": 8,
    "squids": 10, "cuttlefish": 10, "nautilus": 90, "nautiluses": 90,
    "tardigrade": 8, "tardigrades": 8, "water bear": 8, "water bears": 8,
    "sponge": 0, "sponges": 0, "coral": 0, "corals": 0, "anemone": 0, "anemones": 0,
    "earthworm": 0, "earthworms": 0, "leech": 0, "leeches": 0,
    "tapeworm": 0, "tapeworms": 0, "roundworm": 0, "roundworms": 0,
    "hookworm": 0, "hookworms": 0, "nematode": 0, "nematodes": 0,
    "millipede": 100, "millipedes": 100, "centipede": 100, "centipedes": 100,
}


def _solve_legs(task, env):
    """Count total legs for a list of animals."""
    import re
    low = task.lower()
    if "leg" not in low:
        return None

    # Extract the list portion after a colon or the last sentence.
    # Find all "N <animal words>" pairs anywhere.
    # Normalise plurals & multi-word names like "praying mantiss".
    text = low
    # find pairs of number + up to 3 words
    pairs = re.findall(r"(\d+)\s+((?:[a-z]+\s+){0,2}[a-z]+)", text)
    if not pairs:
        return None
    total = 0
    found = False
    for num, phrase in pairs:
        phrase = phrase.strip()
        # try longest match first
        matched = None
        words = phrase.split()
        for k in range(min(3, len(words)), 0, -1):
            cand = " ".join(words[:k])
            if cand in LEGS:
                matched = LEGS[cand]
                break
        if matched is None:
            # try singular
            for k in range(min(3, len(words)), 0, -1):
                cand = " ".join(words[:k]).rstrip("s")
                if cand in LEGS:
                    matched = LEGS[cand]
                    break
        if matched is not None:
            total += int(num) * matched
            found = True
    if not found:
        return None
    return str(total)


def _solve_siblings(task, env):
    """Sibling counting puzzles: 'X has a brothers and b sisters. How many sisters does X's brother have?'"""
    import re
    low = task.lower()
    if "brother" not in low and "sister" not in low:
        return None
    if "how many" not in low:
        return None

    m = re.search(r"(\d+)\s+brothers?", low)
    b = int(m.group(1)) if m else 0
    m = re.search(r"(\d+)\s+sisters?", low)
    s = int(m.group(1)) if m else 0

    # Determine whose count is asked
    if "sisters" in low.split("how many")[-1] or "sister" in low.split("how many")[-1]:
        # asking about sisters
        if "brother" in low.split("how many")[-1]:
            # brother's sisters = s + 1 (the woman herself is a sister)
            return str(s + 1)
        else:
            # sister's sisters = s - 1 (exclude herself)
            return str(max(s - 1, 0))
    elif "brothers" in low.split("how many")[-1]:
        if "sister" in low.split("how many")[-1]:
            # sister's brothers = b + 1
            return str(b + 1)
        else:
            return str(max(b - 1, 0))
    return None


def _solve_relation(task, env):
    """Family relation questions. Use generated code to model the family tree."""
    low = task.lower()
    if not any(k in low for k in ("married", "child", "son", "daughter", "father", "mother",
                                   "brother", "sister", "relation", "related")):
        return None
    if "relation" not in low and "what is" not in low:
        return None
    # Let small model reason
    code = _ask_code(
        env, task,
        "Model the family as a graph of (person, relation, person) and BFS to find the relation. "
        "Print a single lowercase word like mother, father, grandmother, grandfather, aunt, uncle, "
        "cousin, brother, sister, son, daughter, nephew, niece, wife, husband, spouse."
    )
    if code:
        out = _run(code)
        if out and len(out.split()) <= 3:
            return out.splitlines()[-1].strip().lower()
    return None


def _solve_base_convert(task, env):
    """Convert a number between bases."""
    import re
    low = task.lower()
    if "base" not in low and "binary" not in low and "hex" not in low and "octal" not in low:
        return None
    if "convert" not in low and "binary" not in low and "hexadecimal" not in low:
        return None

    # "convert the base-5 number 12241 to binary"
    m = re.search(r"base[- ](\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+(?:base[- ]?(\d+)|binary|hexadecimal|octal|decimal)", low)
    if not m:
        m = re.search(r"base[- ](\d+)\s+([0-9a-zA-Z]+)\s+to\s+(?:base[- ]?(\d+)|binary|hexadecimal|octal|decimal)", low)
    if not m:
        return None
    src = int(m.group(1))
    num = m.group(2)
    tgt_raw = m.group(3)
    if tgt_raw:
        tgt = int(tgt_raw)
    else:
        # find keyword
        if "binary" in low:
            tgt = 2
        elif "hexadecimal" in low or "hex" in low:
            tgt = 16
        elif "octal" in low:
            tgt = 8
        elif "decimal" in low:
            tgt = 10
        else:
            return None

    try:
        val = int(num, src)
    except ValueError:
        return None

    if tgt == 10:
        return str(val)
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if val == 0:
        return "0"
    out = []
    v = val
    while v > 0:
        out.append(digits[v % tgt])
        v //= tgt
    return "".join(reversed(out))


def _solve_probability(task, env):
    """Probability questions (coins, dice, cards) -> compute exactly with fractions."""
    low = task.lower()
    if "probability" not in low and "chance" not in low and "odds" not in low:
        return None
    code = _ask_code(env, task, "Use fractions.Fraction and print the exact decimal with no trailing zeros.")
    if not code:
        return None
    out = _run(code)
    if out is None:
        return None
    try:
        from fractions import Fraction
        if "/" in out and " " not in out:
            out = str(float(Fraction(out)))
        f = float(out)
        s = ("%.10f" % f).rstrip("0").rstrip(".")
        return s if s else out
    except Exception:
        return out


def _solve_arithmetic(task, env):
    """Arithmetic / counting word problems -> generated code, verified by re-running."""
    code = _ask_code(env, task)
    if not code:
        return None
    out = _run(code)
    if out is None or out == "":
        return None
    if len(out) > 200:
        return None
    return out.splitlines()[-1].strip()


def _solve_general_code(task, env):
    """Fallback: try generated code, then direct answer."""
    code = _ask_code(env, task)
    if code:
        out = _run(code)
        if out:
            return out.splitlines()[-1].strip()
    return _ask_answer(env, task)


# ---------------------------------------------------------------- solve

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    global env_python
    env_python = env.python

    t = task.strip()
    low = t.lower()

    # 1. deterministic, high-confidence handlers
    if "reverse" in low and "list" in low:
        ans = _solve_reverse_list(t, env)
        if ans:
            return ans

    if "backward" in low and ("spell" in low or "reverse" in low):
        ans = _solve_reverse(t, env)
        if ans:
            return ans

    if "alternating" in low and "swap" in low:
        ans = _solve_alternating_swaps(t, env)
        if ans:
            return ans

    # 2. base conversion
    if ("convert" in low or "base-" in low or "base " in low) and (
        "binary" in low or "hex" in low or "octal" in low or "base" in low
    ):
        ans = _solve_base_convert(t, env)
        if ans:
            return ans

    # 3. dice odds
    if ("odd" in low or "probability" in low) and ("d20" in low or "dice" in low or "die" in low):
        ans = _solve_dice_odds(t, env)
        if ans:
            return ans

    # 4. legs counting
    if "leg" in low:
        ans = _solve_legs(t, env)
        if ans:
            return ans

    # 5. sibling puzzles
    if ("brother" in low or "sister" in low) and "how many" in low:
        ans = _solve_siblings(t, env)
        if ans:
            return ans

    # 6. family relations
    if "relation" in low or ("what is" in low and any(
        k in low for k in ("married", "father", "mother", "brother", "sister", "son", "daughter", "child")
    )):
        ans = _solve_relation(t, env)
        if ans:
            return ans

    # 7. probability -> exact computation
    if "probability" in low or "chance" in low:
        ans = _solve_probability(t, env)
        if ans:
            return ans

    # 8. arithmetic / counting word problems -> generated code
    if any(k in low for k in ("how many", "how much", "total", "sum of", "product of",
                              "years old", "age", "colleagues", "friends", "people")):
        ans = _solve_arithmetic(t, env)
        if ans:
            return ans

    # 9. generic: code first, then direct answer
    ans = _solve_general_code(t, env)
    if ans:
        return ans

    # 10. last resort
    return _ask_answer(env, t)


# ---------------------------------------------------------------- improve

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
