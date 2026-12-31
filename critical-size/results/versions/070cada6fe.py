
"""Version 3: deterministic handlers for many task families, then LLM-written
Python programs, then a direct LLM answer as last resort."""

import re
import math
import datetime
import itertools
import fractions
from fractions import Fraction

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


def _try_caesar(task):
    """Decrypt a Caesar cipher by trying all shifts and scoring English-ness."""
    tl = task.lower()
    if "caesar" not in tl and "shift cipher" not in tl and "shifted" not in tl:
        return None
    m = re.search(r"(?:cipher|text)\s*:?\s*\n?\s*([A-Za-z0-9 ,\.\-':;\!\?\(\)\"对]+)$", task.strip())
    if not m:
        # take the longest line containing mostly uppercase letters
        lines = [l for l in task.splitlines()]
        cands = [l for l in lines if sum(c.isupper() for c in l) > 0.6 * len(l.replace(" ", ""))]
        if not cands:
            return None
        text = max(cands, key=len)
    else:
        text = m.group(1).strip()
    text = text.strip().strip('"').strip("'")
    if not re.search(r"[A-Za-z]", text):
        return None
    words = {"the", "and", "of", "to", "in", "is", "that", "for", "with", "it", "as", "was",
             "or", "set", "not", "be", "this", "from", "are", "any", "all", "by", "on", "at"}
    best, best_score = None, -1
    for s in range(26):
        dec = "".join(chr((ord(c) - (65 if c.isupper() else 97) - s) % 26 + (65 if c.isupper() else 97))
                      if c.isalpha() else c for c in text)
        lw = re.findall(r"[a-z]+", dec.lower())
        score = sum(w in words for w in lw) * 10 + sum(lw)
        if score > best_score:
            best_score, best = score, dec
    return best.strip() if best else None


def _try_coin(task):
    """Binomial coin-flip probabilities."""
    tl = task.lower()
    m = re.search(r"exactly\s+(\d+)\s+heads\s+in\s+(\d+)\s+(?:fair\s+)?(?:coin\s+)?flips?", tl)
    if not m:
        m = re.search(r"probability of getting\s+(\d+)\s+heads\s+in\s+(\d+)\s+flips?", tl)
    if m:
        k, n = int(m.group(1)), int(m.group(2))
        if k <= n:
            p = Fraction(math.comb(n, k), 2 ** n)
            return _fmt_frac(p)
    m = re.search(r"at\s+least\s+(\d+)\s+heads\s+in\s+(\d+)\s+(?:fair\s+)?(?:coin\s+)?flips?", tl)
    if m:
        k, n = int(m.group(1)), int(m.group(2))
        p = sum(Fraction(math.comb(n, i), 2 ** n) for i in range(k, n + 1))
        return _fmt_frac(p)
    return None


def _fmt_frac(p):
    """Format a probability as an exact decimal if short, else a fraction."""
    f = float(p)
    for digs in range(1, 9):
        if abs(round(f, digs) - f) < 1e-12:
            return ("%.{0}f" % digs).format(f).rstrip("0").rstrip(".") if ("." in ("%.{0}f" % digs).format(f)) else ("%.{0}f" % digs).format(f)
    return "%d/%d" % (p.numerator, p.denominator)


def _try_altswap(task):
    """Minimum swaps to make a binary string alternating."""
    tl = task.lower()
    if "swap" not in tl or "alternat" not in tl:
        return None
    m = re.search(r"alternating:\s*([01]+)", tl)
    if not m:
        m = re.search(r"([01]{4,})", task)
    if not m:
        return None
    s = m.group(1)
    ones = s.count("1")
    zeros = len(s) - ones
    best = None
    for start in ("0", "1"):
        # pattern counts
        if start == "0":
            p_ones = len(s) // 2
        else:
            p_ones = (len(s) + 1) // 2
        if ones != p_ones:
            continue
        mism = sum(1 for i, c in enumerate(s) if (c == "1") != ((i % 2 == 1) if start == "0" else (i % 2 == 0)))
        if mism % 2:
            continue
        swaps = mism // 2
        best = swaps if best is None else min(best, swaps)
    if best is None:
        return "-1"
    return str(best)


MALE = set("william robert james john michael david daniel thomas matthew christopher andrew joshua "
           "joseph charles peter george henry edward frank franklin samuel ronald richard mark paul "
           "steven brian kevin jason jeffrey ryan gary eric nicholas eric adam justin brandon tyler "
           "aaron patrick jack alexander benjamin nathan zachary noah liam mason ethan logan lucas "
           "oliver atlas hector victor harry arthur leo max charlie jake billy dennis douglas greg "
           "philip alan glenn roy carl juan joe tom dan ken neil ian leon leonard martin martin "
           "anthony larry jim steve chris dave mike tommy randy bruce wayne ralph roy eugene russell "
           "randall albert arthur lawrence howard".split())
FEMALE = set("susan mary patricia jennifer linda elizabeth barbara sarah jessica karen nancy lisa "
             "betty margaret sandra ashley kimberly emily donna michelle carol amanda dorothy melissa "
             "deborah stephanie rebecca sharon laura cynthia kathleen amy angela shirley brenda emma "
             "anna pamela nicole helen samantha katherine christine deborah rachel carolyn janet "
             "catherine maria heather olivia diane julie joyce victoria kelly christina joan evelyn "
             "lauren judy megan cheryl andrea hannah martha jacqueline gina gloria teresa ann sara "
             "marilyn kathryn lois eleanor alice jean jane sophia abigail charlotte isabella mia "
             "amelia harriet lucy diana ellen".split())


def _gender(name):
    n = name.strip().lower()
    if n in MALE:
        return "m"
    if n in FEMALE:
        return "f"
    if n.endswith("a") or n.endswith("ah") or n.endswith("ette") or n.endswith("ine") or n.endswith("elle"):
        return "f"
    return "m"


def _try_relations(task):
    """Simple family-graph questions like 'What relation is X to Y?'."""
    tl = task.lower()
    if not re.search(r"what relation is|how is .+ related to|what is .+'s (?:relationship|relation) to", tl):
        return None
    people = {}
    spouses = set()
    # Track "they" = last mentioned couple.
    last_couple = None
    for sent in re.split(r"[.\n]", task):
        s = sent.strip().lower()
        if not s:
            continue
        m = re.search(r"([a-z]+) is married to ([a-z]+)", s)
        if m:
            a, b = m.group(1), m.group(2)
            people.setdefault(a, set())
            people.setdefault(b, set())
            spouses.add(frozenset((a, b)))
            last_couple = (a, b)
            continue
        m = re.search(r"([a-z]+) and ([a-z]+) have a child(?:\s+called|\s+named)?\s+([a-z]+)", s)
        if m:
            a, b, c = m.group(1), m.group(2), m.group(3)
            for p in (a, b, c):
                people.setdefault(p, set())
            people[c] = people.get(c, set()) | {a, b}
            spouses.add(frozenset((a, b)))
            last_couple = (a, b)
            continue
        m = re.search(r"^they have a child(?:\s+called|\s+named)?\s+([a-z]+)", s)
        if m and last_couple:
            c = m.group(1)
            a, b = last_couple
            people.setdefault(c, set())
            people[c] = people.get(c, set()) | {a, b}
            continue
        m = re.search(r"([a-z]+) is the (?:father|mother) of ([a-z]+)", s)
        if m:
            a, b = m.group(1), m.group(2)
            people.setdefault(a, set())
            people.setdefault(b, set())
            people[b] = people.get(b, set()) | {a}
            continue
    m = re.search(r"what relation is\s+([a-z]+)\s+to\s+([a-z]+)", tl)
    if not m:
        return None
    a, b = m.group(1), m.group(2)
    if a not in people or b not in people:
        return None
    rel = _relation(a, b, people, spouses)
    return rel


def _parents_of(x, people):
    return people.get(x, set())


def _children_of(x, people):
    return {c for c in people if x in people.get(c, set())}


def _siblings_of(x, people):
    ps = _parents_of(x, people)
    if not ps:
        return set()
    sibs = set()
    for c in people:
        if c == x:
            continue
        if ps & _parents_of(c, people) and not (_is_ancestor(x, c, people) or _is_ancestor(c, x, people)):
            sibs.add(c)
    return sibs


def _is_ancestor(a, b, people):
    if a == b:
        return False
    stack = [b]
    seen = set()
    while stack:
        cur = stack.pop()
        for p in _parents_of(cur, people):
            if p == a:
                return True
            if p not in seen:
                seen.add(p)
                stack.append(p)
    return False


def _spouse_of(x, spouses):
    for s in spouses:
        if x in s:
            other = tuple(s - {x})[0]
            return other
    return None


def _relation(a, b, people, spouses):
    ga, gb = _gender(a), _gender(b)
    if a == b:
        return "self"
    if _spouse_of(a, spouses) == b:
        return "husband" if ga == "m" else "wife"
    if b in _parents_of(a, people):
        return "son" if ga == "m" else "daughter"
    if a in _parents_of(b, people):
        return "father" if ga == "m" else "mother"
    ps_a, ps_b = _parents_of(a, people), _parents_of(b, people)
    if ps_a and ps_b and ps_a & ps_b and not (_is_ancestor(a, b, people) or _is_ancestor(b, a, people)):
        return "brother" if ga == "m" else "sister"
    sa, sb = _spouse_of(a, spouses), _spouse_of(b, spouses)
    if sb and sb in _parents_of(a, people):
        return "son" if ga == "m" else "daughter"
    if sa and sa in _parents_of(b, people):
        return "father" if ga == "m" else "mother"
    if sb and sb in _parents_of(a, people) is not None and sb and sb in _parents_of(a, people):
        pass
    # in-laws
    if sa and sa in _parents_of(b, people):
        return "father-in-law" if ga == "m" else "mother-in-law"
    if sb and sb in _parents_of(a, people):
        return "son" if ga == "m" else "daughter"
    if sa and _is_ancestor(b, sa, people):
        return "son-in-law" if ga == "m" else "daughter-in-law"
    if sb and _is_ancestor(a, sb, people):
        return "father-in-law" if ga == "m" else "mother-in-law"
    if sa and sa in _siblings_of(b, people):
        return "brother-in-law" if ga == "m" else "sister-in-law"
    if sb and sb in _siblings_of(a, people):
        return "brother-in-law" if ga == "m" else "sister-in-law"
    if sa and sb and sa in _siblings_of(sb, people):
        return "brother-in-law" if ga == "m" else "sister-in-law"
    if sa and sb and sb in _siblings_of(sa, people):
        return "brother-in-law" if ga == "m" else "sister-in-law"
    # grandparents
    if any(_is_ancestor(a, p, people) for p in ps_b):
        return "grandfather" if ga == "m" else "grandmother"
    if any(_is_ancestor(b, p, people) for p in ps_a):
        return "grandson" if ga == "m" else "granddaughter"
    for p in ps_b:
        if a in _siblings_of(p, people):
            return "uncle" if ga == "m" else "aunt"
    for p in ps_a:
        if b in _siblings_of(p, people):
            return "nephew" if ga == "m" else "niece"
    for pa in ps_a:
        for pb in ps_b:
            if _siblings_of(pa, people) & {pb} or _siblings_of(pb, people) & {pa}:
                return "cousin"
    return None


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


def _code_answer(task, env):
    """Have the small model write a program that prints the answer; run it."""
    prompt = (
        "Write a complete Python 3 program (standard library only) that computes the "
        "answer to the task below and prints exactly the final answer and nothing else. "
        "No input(), no explanation, no example usage.\n\nTask: " + task[:1500]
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
    for handler in (_try_eval, _try_base, _try_bits, _try_dice, _try_caesar,
                    _try_coin, _try_altswap, _try_reverse, _try_digitsum,
                    _try_dates, _try_units