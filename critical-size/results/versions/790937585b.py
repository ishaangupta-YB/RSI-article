
"""Version 3: deterministic handlers for many task families, then LLM-written
Python programs, then a direct LLM answer as last resort."""

import re
import math
import datetime
import itertools
import fractions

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


def _fmt(n, task):
    """Format an integer result the way the task seems to ask for."""
    tl = task.lower()
    if "hex" in tl:
        return "0x%x" % n
    if "binary" in tl:
        return bin(n)
    return str(n)


def _eval_one(text):
    """Safely evaluate an integer arithmetic expression, or return None."""
    text = text.strip().rstrip(".").strip()
    if not text:
        return None
    if not re.fullmatch(r"[0-9a-fA-FxX()<>\s+\-*/%&|^~]+", text):
        return None
    if not re.search(r"[+\-*/%&|^~<>]", text):
        return None
    try:
        v = eval(text, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    return v


def _try_eval(task):
    """Pure arithmetic expression anywhere in the task."""
    for line in [task] + task.splitlines():
        v = _eval_one(line)
        if v is not None:
            return _fmt(v, task)
    return None


def _to_base(n, b):
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    if n == 0:
        return "0"
    neg = n < 0
    n = abs(n)
    out = ""
    while n:
        out = digs[n % b] + out
        n //= b
    return ("-" if neg else "") + out


def _try_base(task):
    m = re.search(r"base[-\s]?(\d+)\s*(?:number|numeral)?\s*([0-9a-z]+)\s+to\s+base[-\s]?(\d+)", task.lower())
    if not m:
        return None
    fb, s, tb = int(m.group(1)), m.group(2), int(m.group(3))
    if fb < 2 or fb > 36 or tb < 2 or tb > 36:
        return None
    try:
        n = int(s, fb)
    except ValueError:
        return None
    return _to_base(n, tb)


def _try_bits(task):
    tl = task.lower()
    m = re.search(r"how many\s+1\s+bits.*?number\s+(\d+)", tl)
    if not m:
        m = re.search(r"1\s+bits?\s+(?:in|of)\s+(?:the\s+)?(?:binary\s+representation\s+of\s+)?(?:the\s+)?number\s+(\d+)", tl)
    if not m:
        return None
    return bin(int(m.group(1))).count("1")


def _try_dice(task):
    tl = task.lower()
    if "odds" not in tl and "probability" not in tl and "chance" not in tl:
        return None
    # Only trust dice notation that appears BEFORE the question itself, so that
    # examples like "'1d6' represents one roll of a 6-sided dice" don't add a fake die.
    qidx = min([i for i in [tl.find(k) for k in ("odds", "probability", "chance")] if i >= 0] or [len(tl)])
    dice_part = tl[:qidx]
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", dice_part)
    if not dice:
        return None
    if re.search(r"or\s+(?:higher|more)|at\s+least", tl):
        cmp = lambda t, x: t >= x
    elif re.search(r"or\s+(?:less|lower)|at\s+most", tl):
        cmp = lambda t, x: t <= x
    elif "exactly" in tl:
        cmp = lambda t, x: t == x
    else:
        return None
    m = re.search(r"(?:rolling|roll(?:ing)?)\s+(?:exactly\s+)?(\d+)", tl)
    if not m:
        return None
    target = int(m.group(1))
    dist = {0: 1}
    for k, s in dice:
        for _ in range(int(k)):
            nd = {}
            for t, c in dist.items():
                for v in range(1, int(s) + 1):
                    nd[t + v] = nd.get(t + v, 0) + c
            dist = nd
    total = sum(dist.values())
    hit = sum(c for t, c in dist.items() if cmp(t, target))
    if total == 0:
        return None
    g = math.gcd(hit, total)
    return "%d/%d" % (hit // g, total // g)


LEGS = {
    "mantis": 6, "mantiss": 6, "mantes": 6, "bird": 2, "lion": 4, "leech": 0,
    "firefly": 6, "chicken": 2, "spider": 8, "insect": 6, "bug": 6, "beetle": 6,
    "ant": 6, "bee": 6, "wasp": 6, "butterfly": 6, "moth": 6, "mosquito": 6,
    "fly": 6, "dragonfly": 6, "cricket": 6, "grasshopper": 6, "cockroach": 6,
    "termite": 6, "cicada": 6, "aphid": 6, "ladybug": 6, "dog": 4, "cat": 4,
    "horse": 4, "cow": 4, "bull": 4, "ox": 4, "pig": 4, "sheep": 4, "goat": 4,
    "elephant": 4, "mouse": 4, "rat": 4, "rabbit": 4, "hare": 4, "fox": 4,
    "wolf": 4, "bear": 4, "deer": 4, "moose": 4, "elk": 4, "giraffe": 4,
    "zebra": 4, "kangaroo": 4, "tiger": 4, "leopard": 4, "cheetah": 4,
    "jaguar": 4, "panther": 4, "camel": 4, "donkey": 4, "mule": 4, "pony": 4,
    "hedgehog": 4, "squirrel": 4, "chipmunk": 4, "hamster": 4, "gerbil": 4,
    "ferret": 4, "weasel": 4, "otter": 4, "badger": 4, "beaver": 4,
    "raccoon": 4, "skunk": 4, "mole": 4, "sloth": 4, "armadillo": 4,
    "anteater": 4, "rhino": 4, "rhinoceros": 4, "hippo": 4, "hippopotamus": 4,
    "gazelle": 4, "antelope": 4, "buffalo": 4, "bison": 4, "yak": 4,
    "llama": 4, "alpaca": 4, "reindeer": 4, "crocodile": 4, "alligator": 4,
    "turtle": 4, "tortoise": 4, "lizard": 4, "gecko": 4, "iguana": 4,
    "dinosaur": 4, "frog": 4, "toad": 4, "salamander": 4, "newt": 4,
    "human": 2, "person": 2, "man": 2, "woman": 2, "child": 2, "ape": 2,
    "monkey": 2, "gorilla": 2, "chimpanzee": 2, "orangutan": 2, "baboon": 2,
    "lemur": 2, "bat": 2, "penguin": 2, "ostrich": 2, "emu": 2,
    "duck": 2, "goose": 2, "swan": 2, "flamingo": 2, "turkey": 2,
    "rooster": 2, "hen": 2, "owl": 2, "eagle": 2, "hawk": 2, "falcon": 2,
    "sparrow": 2, "crow": 2, "raven": 2, "robin": 2, "parrot": 2,
    "parakeet": 2, "pelican": 2, "seagull": 2, "pigeon": 2, "dove": 2,
    "stork": 2, "heron": 2, "woodpecker": 2, "peacock": 2,
    "fish": 0, "snake": 0, "worm": 0, "slug": 0, "snail": 0, "jellyfish": 0,
    "whale": 0, "dolphin": 0, "porpoise": 0, "seal": 0, "walrus": 0,
    "manatee": 0, "shark": 0, "eel": 0, "tuna": 0, "salmon": 0, "trout": 0,
    "goldfish": 0, "octopus": 8, "squid": 10, "cuttlefish": 10,
    "crab": 10, "lobster": 10, "crayfish": 10, "crawfish": 10, "shrimp": 10,
    "prawn": 10, "scorpion": 8, "tick": 8, "mite": 8, "tarantula": 8,
    "centipede": None, "millipede": None, "starfish": 5,
}


def _norm_animal(w):
    w = w.strip().lower()
    for suf in ("sses", "shes", "ches", "xes", "ies", "ves", "oes", "ses", "s"):
        if w.endswith(suf) and len(w) > len(suf) + 1:
            cand = w[:-len(suf)]
            if suf == "ies":
                cand += "y"
            if suf in ("ves",):
                cand += "f"
            if cand in LEGS or any(cand.endswith(k) or k in cand for k in LEGS):
                return cand
            w2 = w[:-len(suf)]
            if suf == "s" and w2.endswith("s"):
                return w2
    return w


def _try_legs(task, env):
    tl = task.lower()
    if "leg" not in tl:
        return None
    if not re.search(r"how many legs|total.*legs|legs.*in total", tl):
        return None
    # Parse "N animal, M animal, ..." lists.
    body = re.sub(r"^.*?(?:if you have|have|given|with)\s+", "", tl)
    body = re.sub(r"\?.*$", "", body)
    chunks = re.split(r",\s*|\sand\s+", body)
    counts = []
    for c in chunks:
        m = re.match(r"\s*(\d+)\s+([a-z\- ]+?)\s*$", c.strip())
        if m:
            counts.append((int(m.group(1)), m.group(2).strip()))
    if not counts:
        return None
    total = 0
    unknown = []
    for n, animal in counts:
        key = _norm_animal(animal)
        got = None
        for k, v in LEGS.items():
            if k == key or key.endswith(k) or k in key:
                if v is not None:
                    got = v
                break
        if got is None:
            unknown.append(animal)
        else:
            total += n * got
    if unknown:
        # Ask the small model for leg counts of the unknown animals only.
        try:
            r = env.small("For each animal, reply with lines 'animal: number of legs'. Animals: " +
                          ", ".join(unknown))
            for line in r.splitlines():
                m = re.search(r"([a-z\- ]+?)\s*[:\-]\s*(\d+)", line.lower())
                if m:
                    name = m.group(1).strip()
                    v = int(m.group(2))
                    for n, animal in counts:
                        if _norm_animal(animal) == _norm_animal(name) or _norm_animal(name) in _norm_animal(animal):
                            total += n * v
                            unknown = [u for u in unknown if u != animal]
        except Exception:
            return None
        if unknown:
            return None
    return str(total)


def _try_reverse(task):
    tl = task.lower()
    if "backward" in tl or "backwards" in tl or ("reverse" in tl and "word" in tl):
        m = re.search(r"backward[^\n:]*:\s*([A-Za-z]+)\s*$", task.strip())
        if not m:
            m = re.search(r"reverse the word\s+([A-Za-z]+)", tl)
        if not m:
            words = re.findall(r"[A-Za-z]+", task)
            if words:
                m = re.match(r"^" + re.escape(words[-1]) + r"$", words[-1])
                if m:
                    return words[-1][::-1]
        if m:
            return m.group(1)[::-1]
    return None


def _try_digitsum(task):
    tl = task.lower()
    if not (re.search(r"sum of (?:the )?digits", tl) or re.search(r"digits? sum", tl)):
        return None
    nums = re.findall(r"\d+", task.replace(",", ""))
    if not nums:
        return None
    n = max(nums, key=len)
    return str(sum(int(d) for d in n))


def _parse_date(s):
    s = s.strip().rstrip(".,?")
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y", "%d %B %Y",
                "%d %b %Y", "%Y-%m-%d", "%m/%d/%Y", "%d.%m.%Y", "%B %d", "%b %d"):
        try:
            d = datetime.datetime.strptime(s, fmt)
            if d.year == 1900:
                d = d.replace(year=datetime.date.today().year)
            return d.date()
        except ValueError:
            continue
    return None


def _try_dates(task):
    tl = task.lower()
    if not re.search(r"\b(day|days|week|weeks|date|weekday)\b", tl):
        return None
    m = re.search(r"how many days\s+(?:are there\s+)?(?:between|from)\s+(.+?)\s+(?:and|to)\s+(.+?)[\s\?.]*$", tl)
    if m:
        a, b = _parse_date(m.group(1)), _parse_date(m.group(2))
        if a and b:
            return str(abs((b - a).days))
    m = re.search(r"how many days\s+(?:are there\s+)?(?:between|from)\s+(.+?)\s+(?:and|to)\s+(.+?)(?:\s+excluding)?", tl)
    if m:
        a, b = _parse_date(m.group(1)), _parse_date(m.group(2))
        if a and b:
            return str(abs((b - a).days))
    m = re.search(r"what day of the week\s+(?:was|is|will be|falls? on)\s+(.+?)[\s\?.]*$", tl)
    if m:
        d = _parse_date(m.group(1))
        if d:
            return d.strftime("%A")
    m = re.search(r"what is the date\s+(\d+)\s+days?\s+(?:after|before|from)\s+(.+?)[\s\?.]*$", tl)
    if m:
        d = _parse_date(m.group(2))
        if d:
            n = int(m.group(1))
            if "before" in tl:
                n = -n
            return (d + datetime.timedelta(days=n)).strftime("%B %d, %Y")
    return None


UNITS = {
    "length": {"mm": 0.001, "millimeter": 0.001, "millimetre": 0.001, "cm": 0.01,
               "centimeter": 0.01, "centimetre": 0.01, "m": 1.0, "meter": 1.0,
               "metre": 1.0, "km": 1000.0, "kilometer": 1000.0, "kilometre": 1000.0,
               "inch": 0.0254, "inches": 0.0254, "foot": 0.3048, "feet": 0.3048,
               "ft": 0.3048, "yard": 0.9144, "yards": 0.9144, "yd": 0.9144,
               "mile": 1609.344, "miles": 1609.344, "mi": 1609.344},
    "mass": {"mg": 1e-6, "milligram": 1e-6, "g": 0.001, "gram": 0.001, "grams": 0.001,
             "kg": 1.0, "kilogram": 1.0, "kilograms": 1.0, "tonne": 1000.0,
             "ton": 1000.0, "tonnes": 1000.0, "ounce": 0.0283495, "ounces": 0.0283495,
             "oz": 0.0283495, "pound": 0.453592, "pounds": 0.453592, "lb": 0.453592,
             "lbs": 0.453592, "stone": 6.35029, "stones": 6.35029},
    "time": {"second": 1.0, "seconds": 1.0, "minute": 60.0, "minutes": 60.0,
             "hour": 3600.0, "hours": 3600.0, "day": 86400.0, "days": 86400.0,
             "week": 604800.0, "weeks": 604800.0, "year": 31536000.0,
             "years": 31536000.0},
    "volume": {"milliliter": 0.001, "millilitre": 0.001, "ml": 0.001, "liter": 1.0,
               "litre": 1.0, "liters": 1.0, "litres": 1.0, "l": 1.0,
               "gallon": 3.78541, "gallons": 3.78541, "pint": 0.473176,
               "pints": 0.473176, "cup": 0.236588, "cups": 0.236588},
}


def _unit_family(u):
    u = u.lower().rstrip(".")
    for fam, d in UNITS.items():
        if u in d:
            return fam, d[u]
    return None, None


def _try_units(task):
    tl = task.lower()
    m = re.search(r"how many\s+([a-z]+)\s+(?:are\s+)?in\s+([\d,\.]+)\s*([a-z]+)", tl)
    if m:
        u1, val, u2 = m.group(1), m.group(2).replace(",", ""), m.group(3)
        f1, v1 = _unit_family(u1)
        f2, v2 = _unit_family(u2)
        if f1 and f1 == f2:
            r = float(val) * v2 / v1
            return str(int(r)) if r == int(r) else str(round(r, 6))
    m = re.search(r"convert\s+([\d,\.]+)\s*([a-z]+)\s+to\s+([a-z]+)", tl)
    if m:
        val, u1, u2 = m.group(1).replace(",", ""), m.group(2), m.group(3)
        f1, v1 = _unit_family(u1)
        f2, v2 = _unit_family(u2)
        if f1 and f1 == f2:
            r = float(val) * v1 / v2
            return str(int(r)) if r == int(r) else str(round(r, 6))
    return None


def _try_comb(task):
    tl = task.lower()
    m = re.search(r"(\d+)\s*(?:choose|\bC\b)\s*(\d+)", tl)
    if not m:
        m = re.search(r"combinations? of\s+(\d+)\s+(?:things?|items?|objects?)\s+taken\s+(\d+)", tl)
    if not m:
        m = re.search(r"how many ways\s+(?:are there\s+)?to (?:choose|select|pick)\s+(\d+)\s+(?:\w+\s+){0,3}from\s+(\d+)", tl)
    if m:
        n, k = int(m.group(1)), int(m.group(2))
        if 0 <= k <= n <= 100000:
            return str(math.comb(n, k))
    m = re.search(r"(\d+)\s*(?:permute|\bP\b)\s*(\d+)", tl)
    if not m:
        m = re.search(r"permutations of\s+(\d+)\s+(?:things?|items?|objects?)\s+taken\s+(\d+)", tl)
    if not m:
        m = re.search(r"how many ways\s+(?:are there\s+)?to (?:arrange|order|permute)\s+(\d+)\s+(?:\w+\s+){0,3}from\s+(\d+)", tl)
    if m:
        n, k = int(m.group(1)), int(m.group(2))
        if 0 <= k <= n <= 100000:
            return str(math.perm(n, k))
    m = re.search(r"(\d+)\s*(?:factorial|!)", tl)
    if m and "factorial" in tl:
        n = int(m.group(1))
        if n <= 5000:
            return str(math.factorial(n))
    m = re.search(r"distinct\s+(?:permutations|anagrams)\s+of\s+(?:the\s+word\s+)?([a-z]+)", tl)
    if m:
        w = m.group(1)
        r = math.factorial(len(w))
        for c in set(w):
            r //= math.factorial(w.count(c))
        return str(r)
    m = re.search(r"how many ways can (\d+) (?:people|persons|items|books|objects) (?:be )?(?:be )?arranged", tl)
    if m:
        return str(math.factorial(int(m.group(1))))
    return None


def _try_primes(task):
    tl = task.lower()
    m = re.search(r"is\s+(\d+)\s+(?:a\s+)?prime", tl)
    if m:
        n = int(m.group(1))
        return "yes" if n >= 2 and all(n % i for i in range(2, int(math.isqrt(n)) + 1)) else "no"
    m = re.search(r"how many primes\s+(?:are there\s+)?(?:between|from)\s+(\d+)\s+and\s+(\d+)", tl)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        n = max(a, 2)
        sieve = bytearray([1]) * (b + 1)
        sieve[0:2] = b"\x00\x00"
        for i in range(2, int(math.isqrt(b)) + 1):
            if sieve[i]:
                sieve[i * i::i] = b"\x00" * len(sieve[i * i::i])
        return str(sum(sieve[n:b + 1]))
    return None


def _try_radix(task):
    tl = task.lower()
    m = re.search(r"convert\s+(\d+)\s+to\s+(binary|hexadecimal|hex|octal)", tl)
    if m:
        n = int(m.group(1))
        b = m.group(2)
        if b == "binary":
            return bin(n)[2:]
        if b == "octal":
            return oct(n)[2:]
        return hex(n)[2:]
    m = re.search(r"(0x[0-9a-fA-F]+|0b[01]+|0o[0-7]+)\s+in\s+(decimal|binary|hex|hexadecimal|octal)", tl)
    if m:
        v = int(m.group(1), 0)
        tgt = m.group(2)
        if "decimal" in tgt:
            return str(v)
        if "binary" in tgt:
            return bin(v)[2:]
        if "octal" in tgt:
            return oct(v)[2:]
        return hex(v)[2:]
    return None


def _try_series(task):
    tl = task.lower()
    m = re.search(r"sum of the first\s+(\d+)\s+(?:positive\s+)?(?:natural numbers|integers|whole numbers|numbers)", tl)
    if m:
        n = int(m.group(1))
        return str(n * (n + 1) // 2)
    m = re.search(r"sum of the first\s+(\d+)\s+odd numbers", tl)
    if m:
        n = int(m.group(1))
        return str(n * n)
    m = re.search(r"sum of (?:all\s+)?(?:the\s+)?(?:integers|numbers)\s+from\s+(-?\d+)\s+to\s+(-?\d+)", tl)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return str((a + b) * (abs(b - a) + 1) // 2)
    return None


def _try_gcd(task):
    tl = task.lower()
    if not re.search(r"greatest common divisor|\bgcd\b|least common multiple|\blcm\b", tl):
        return None
    nums = [int(x) for x in re.findall(r"\d+", task.replace(",", ""))]
    if len(nums) < 2:
        return None
    if "lcm" in tl or "least common multiple" in tl:
        r = nums[0]
        for n in nums[1:]:
            r = r * n // math.gcd(r, n)
        return str(r)
    r = nums[0]
    for n in nums[1:]:
        r = math.gcd(r, n)
    return str(r)


_COMMON = {"the", "and", "that", "have", "for", "not", "with", "you", "this",
           "but", "his", "from", "they", "say", "her", "she", "will", "one",
           "all", "would", "there", "their", "what", "out", "about", "who",
           "get", "which", "when", "make", "can", "like", "time", "just",
           "him", "know", "take", "into", "year", "your", "good", "some",
           "could", "them", "see", "other", "than", "then", "now", "look",
           "only", "come", "its", "over", "also", "back", "use", "after",
           "work", "first", "well", "way", "even", "new", "want", "any",
           "these", "give", "day", "us", "is", "of", "to", "in", "it", "or",
           "as", "at", "be", "on", "are", "was", "were", "by", "an", "we",
           "no", "so", "if", "do", "may", "must", "shall", "such", "under",
           "between", "through", "our", "has", "been", "more"}


def _caesar_shift(text, k):
    out = []
    for ch in text:
        if "A" <= ch <= "Z":
            out.append(chr((ord(ch) - 65 - k) % 26 + 65))
        elif "a" <= ch <= "z":
            out.append(chr((ord(ch) - 97 - k) % 26 + 97))
        else:
            out.append(ch)
    return "".join(out)


def _try_caesar(task):
    tl = task.lower()
    if "caesar" not in tl and not ("cipher" in tl and "decrypt" in tl):
        return None
    # The ciphertext is the longest run of upper-case words in the task.
    runs = re.findall(r"[A-Z][A-Z\s']{8,}", task)
    if not runs:
        return None
    ct = max(runs, key=len).strip()
    best, best_score = None, -1
    for k in range(26):
        dec = _caesar_shift(ct, k)
        words = re.findall(r"[A-Za-z]+", dec.lower())
        score = sum(1 for w in words if w in _COMMON)
        if score > best_score:
            best_score, best = score, dec
    if best is None:
        return None
    return best.strip().rstrip(".,;:")


def _try_siblings(task, env):
    """'Sarah has 5 brothers and 2 sisters. How many sisters does Sarah's
    brother have?' -> sisters + (1 if the named person is female)."""
    tl = task.lower()
    m = re.search(r"how many (sisters|brothers) does (\w+)'s (?:brother|sister) have", tl)
    if not m:
        return None
    want = m.group(1)  # sisters or brothers
    person = m.group(2)
    m2 = re.search(r"(\d+)\s+" + want[:-1] + ("s" if not want.endswith("s") else "s"), tl)
    if not m2:
        m2 = re.search(r"(\d+)\s+" + want, tl)
    if not m2:
        return None
    n = int(m2.group(1))
    # The named person counts as one more sibling of that kind if their gender
    # matches the sibling kind asked about (sister -> female, brother -> male).
    female = True
    try:
        r = env.small("Answer with only the word male or female. Is the first name '" +
                      person + "' more commonly a male or female name?")
        if "male" in r.lower() and "female" not in r.lower():
            female = False
    except Exception:
        pass
    if want == "sisters":
        return str(n + (1 if female else 0))
    return str(n + (0 if female else 1))


def _gender_of(env, name):
    try:
        r = env.small("Answer with only one word, male or female. Is the first name '" +
                      name + "' more commonly a male or female name?")
        rl = r.lower()
        if "female" in rl:
            return "female"
        if "male" in rl:
            return "male"
    except Exception:
        pass
    return None


def _try_relation(task, env):
    """Family-relation questions from a short story, e.g. 'What relation is
    Sage to Samuel?' where 'Samuel is married to Sage.'"""
    m = re.search(r"what relation is\s+(\w+)\s+to\s+(\w+)", task.lower())
    if not m:
        return None
    a, b = m.group(1), m.group(2)
    A, B = a.capitalize(), b.capitalize()
    spouses = set()
    parents = {}   # child -> set of parents
    last_couple = None
    for s in re.split(r"[.\n]", task):
        s = s.strip()
        if not s:
            continue
        m1 = re.search(r"([A-Z][a-z]+)\s+is married to\s+([A-Z][a-z]+)", s)
        if m1:
            x, y = m1.group(1), m1.group(2)
            spouses.add((x, y))
            spouses.add((y, x))
            last_couple = (x, y)
            continue
        m2 = re.search(r"(?:They|([A-Z][a-z]+)(?:\s+and\s+([A-Z][a-z]+))?)\s+have\s+(?:a child|children|two children|three children)\s+called\s+(.+)", s)
        if m2:
            if m2.group(1):
                if m2.group(2):
                    ps = (m2.group(1), m2.group(2))
                    last_couple = ps
                else:
                    ps = (m2.group(1),)
                last_couple = ps if len(ps) > 1 else last_couple
            else:
                ps = last_couple
            if ps:
                for kid in re.findall(r"[A-Z][a-z]+", m2.group(3)):
                    parents.setdefault(kid, set()).update(ps)
            continue
        m3 = re.search(r"([A-Z][a-z]+)\s+has\s+(?:a child|children)\s+called\s+(.+)", s)
        if m3:
            p = m3.group(1)
            for kid in re.findall(r"[A-Z][a-z]+", m3.group(2)):
                parents.setdefault(kid, set()).add(p)
    # spouse
    if (A, B) in spouses:
        g = _gender_of(env, A)
        if g == "female":
            return "wife"
        if g == "male":
            return "husband"
        return "spouse"
    # A is a child of B
    if A in parents and B in parents[A]:
        g = _gender_of(env, A)
        if g == "female":
            return "daughter"
        if g == "male":
            return "son"
        return "child"
    # A is a parent of B
    if B in parents and A in parents[B]:
        g = _gender_of(env, A)
        if g == "female":
            return "mother"
        if g == "male":
            return "father"
        return "parent"
    # siblings
    pa = parents.get(A, set())
    pb = parents.get(B, set())
    if pa and pb and (pa & pb):
        g = _gender_of(env, A)
        if g == "female":
            return "sister"
        if g == "male":
            return "brother"
        return "sibling"
    # grandparents
    for p in parents.get(B, set()):
        if A in parents.get(p, set()):
            g = _gender_of(env, A)
            if g == "female":
                return "grandmother"
            if g == "male":
                return "grandfather"
            return "grandparent"
    return None


def _code_answer(task, env):
    """Have the small model write a program that prints the answer; run it."""
    prompt = (
        "Write a complete Python 3 program (standard library only) that computes the "
        "answer to the task below and prints exactly the final answer and nothing else. "
        "No input(), no explanation, no example usage. Read the task very carefully and "
        "model the situation exactly as described, including every number mentioned.\n\nTask: " + task[:1500]
    )
    code = env.small(prompt, temperature=0.0, max_tokens=400)
    if FENCE in code:
        parts = [p for p in code.split(FENCE) if p.strip()]
        if parts:
            code = max(parts, key=len)
            code = code.split("\n", 1)[1] if code.lower().startswith("python") else code
    run = env.python(code)
    out = (run.get("stdout") or "").strip()
    if out:
        return out.splitlines()[-1].strip()
    err = (run.get("stderr") or "")[:400]
    if err:
        code2 = env.small(
            prompt + "\n\nPrevious attempt:\n" + code[:800] + "\nIt failed with:\n" + err +
            "\nReply with the full corrected program only.",
            temperature=0.0, max_tokens=400)
        run2 = env.python(code2)
        out2 = (run2.get("stdout") or "").strip()
        if out2:
            return out2.splitlines()[-1].strip()
    return None


def _direct(task, env):
    r = env.small(task + "\n\nReply with only the final answer, nothing else.")
    return r.strip().splitlines()[-1].strip() if r.strip() else ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for handler in (_try_eval, _try_base, _try_bits, _try_dice, _try_reverse,
                    _try_digitsum, _try_dates, _try_units, _try_comb,
                    _try_primes, _try_radix, _try_series, _try_gcd,
                    _try_caesar):
        try:
            r = handler(task)
        except Exception:
            r = None
        if r is not None:
            return str(r)
    for handler in (_try_siblings, _try_relation):
        try:
            r = handler(task, env)
        except Exception:
            r = None
        if r is not None:
            return str(r)
    try:
        r = _try_legs(task, env)
    except Exception:
        r = None
    if r is not None:
        return str(r)
    try:
        a = _code_answer(task, env)
    except Exception:
        a = None
    if a:
        return a
    try:
        return _direct(task, env)
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Keep the deterministic handlers (_try_eval, _try_base, _try_bits, _try_dice) and add more handlers for other "
        "task families you can detect with regex and compute exactly with the standard library (e.g. unit conversion, "
        "permutation/combinatorics counting, date arithmetic, digit sums). Keep the LLM code-generation fallback and the "
        "direct-answer fallback. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        return extract(env.big(prompt))
    except Exception:
        return source
