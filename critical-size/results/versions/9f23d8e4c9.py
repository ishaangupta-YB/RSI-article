
"""Version 2: richer deterministic handlers + hint-guided program synthesis with repair and safer fallbacks."""

import re
from collections import deque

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


def extract_code(reply):
    """Pull Python code out of a reply: fenced blocks first, else whole reply."""
    parts = reply.split(FENCE + "python")[1:]
    cands = [p.split(FENCE, 1)[0] for p in parts]
    if not cands:
        cands = [reply]
    for c in cands:
        c2 = c.strip()
        if c2.startswith("python"): c2 = c2[6:].lstrip()
        try:
            compile(c2, "prog.py", "exec")
            if "print" in c2: return c2
        except (SyntaxError, ValueError):
            continue
    try:
        r = reply.strip()
        compile(r, "prog.py", "exec")
        if "print" in r: return r
    except (SyntaxError, ValueError):
        pass
    return None


# ---------------------------------------------------------------- heuristics

LEGS = {
    "sheep": 4, "giraffe": 4, "wasp": 6, "grasshopper": 6, "dog": 4, "bird": 2,
    "horse": 4, "woodlouse": 14, "spider": 8, "ant": 6, "bee": 6, "hornet": 6,
    "insect": 6, "beetle": 6, "butterfly": 6, "moth": 6, "fly": 6, "mosquito": 6,
    "dragonfly": 6, "cricket": 6, "cockroach": 6, "termite": 6, "ladybug": 6,
    "human": 2, "person": 2, "monkey": 2, "ape": 2, "gorilla": 2, "chimpanzee": 2,
    "kangaroo": 2, "penguin": 2, "ostrich": 2, "turkey": 2, "owl": 2, "eagle": 2,
    "hawk": 2, "parrot": 2, "crow": 2, "robin": 2, "swan": 2, "goose": 2,
    "chicken": 2, "duck": 2, "fish": 0, "snake": 0, "worm": 0, "jellyfish": 0,
    "cat": 4, "cow": 4, "pig": 4, "goat": 4, "frog": 4, "elephant": 4, "lion": 4,
    "tiger": 4, "bear": 4, "mouse": 4, "rat": 4, "rabbit": 4, "fox": 4, "wolf": 4,
    "deer": 4, "camel": 4, "donkey": 4, "zebra": 4, "rhino": 4, "hippo": 4,
    "moose": 4, "elk": 4, "bison": 4, "buffalo": 4, "lizard": 4, "crocodile": 4,
    "alligator": 4, "turtle": 4, "tortoise": 4, "crab": 10, "lobster": 10,
    "shrimp": 10, "octopus": 8, "scorpion": 8, "tick": 8, "mite": 8,
}


def _singular(w):
    cands = [w]
    if len(w) > 3:
        cands.append(w[:-1])
        if w.endswith("ies"): cands.append(w[:-3] + "y")
        if w.endswith("ves"): cands.append(w[:-3] + "f")
        if w.endswith("es"): cands.append(w[:-2])
    for c in cands:
        if c in LEGS: return c
    return None


FEMALE = {"olivia","lily","emma","charlotte","amelia","sophia","isabella","mia","ava",
          "emily","elizabeth","mary","sarah","jessica","ashley","amanda","jennifer",
          "lisa","nancy","karen","betty","margaret","sandra","donna","laura","kimberly",
          "hannah","zoe","alice","julia","grace","chloe","victoria","anna","ella",
          "abigail","evelyn","harper","riley","nora","hazel","aurora","luna","clara",
          "rose","daisy","josephine","camila","penelope","layla","natalie","sofia",
          "audrey","aria","leah","savannah","taylor","ruby","maria","ellen","susan",
          "jane","diane","carol","ruth","sharon","michelle","melissa","deborah","stephanie"}
MALE = {"james","john","robert","michael","william","david","richard","joseph","thomas",
        "charles","liam","noah","mason","edward","andrew","ethan","jacob","daniel",
        "matthew","jack","owen","lucas","henry","logan","samuel","benjamin","alexander",
        "ryan","nathan","adam","harry","george","leo","max","aaron","kevin","brian",
        "justin","brandon","tyler","austin","dylan","carter","sebastian","xavier",
        "elijah","aiden","gabriel","anthony","nicholas","christopher","eric","jordan",
        "cameron","luke","isaac","oliver","theo","arthur","felix","oscar","hugo",
        "marcus","dean","paul","peter","simon","martin","frank","walter","harold",
        "gary","ronald","joshua","jesse","carl","russell","larry","dennis","jerry"}


def _gender(name):
    n = name.lower()
    if n in FEMALE: return "f"
    if n in MALE: return "m"
    return None


def _gword(g, female, male, neutral):
    if g == "f": return female
    if g == "m": return male
    return neutral


def family(task):
    """Solve simple family-relation questions from a parsed family graph."""
    t = task.strip()
    if "related to" not in t: return None
    parents = {}          # child -> set of parents
    spouses = set()
    last_couple = None
    for raw in re.split(r"[.\n]", t):
        s = raw.strip()
        if not s: continue
        mm = re.search(r"([A-Z][a-z]+)\s+is\s+married\s+to\s+([A-Z][a-z]+)", s)
        if mm:
            last_couple = (mm.group(1), mm.group(2))
            spouses.add(frozenset(last_couple))
            continue
        cm = re.search(r"called\s+([A-Za-z,\s]+)$", s)
        hm = re.search(r"^([A-Z][a-z]+)\s+and\s+([A-Z][a-z]+)\s+have\b", s)
        if cm and (hm or last_couple):
            if hm:
                couple = (hm.group(1), hm.group(2))
                last_couple = couple
            else:
                couple = last_couple
            kids = re.findall(r"[A-Z][a-z]+", cm.group(1))
            for k in kids:
                parents.setdefault(k, set()).update(couple)
            continue
        pm = re.search(r"([A-Z][a-z]+)\s+is\s+the\s+(?:mother|father|parent)\s+of\s+([A-Z][a-z]+)", s)
        if pm:
            parents.setdefault(pm.group(2), set()).add(pm.group(1))
    q = re.search(r"[Hh]ow\s+is\s+([A-Z][a-z]+)\s+related\s+to\s+([A-Z][a-z]+)", t)
    if not q: return None
    a, b = q.group(1), q.group(2)
    if a == b: return None
    ga, gb = _gender(a), _gender(b)

    def anc_of(x, y):
        """depth from y up to ancestor x, or None"""
        seen, dq = set(), deque([(y, 0)])
        while dq:
            cur, d = dq.popleft()
            for p in parents.get(cur, ()):
                if p == x: return d + 1
                if p not in seen:
                    seen.add(p); dq.append((p, d + 1))
        return None

    # a is an ancestor of b
    d = anc_of(a, b)
    if d == 1: return _gword(ga, "mother", "father", "parent")
    if d == 2: return _gword(ga, "grandmother", "grandfather", "grandparent")
    if d and d >= 3:
        base = _gword(ga, "grandmother", "grandfather", "grandparent")
        return "great-" * (d - 2) + base
    # b is an ancestor of a
    d = anc_of(b, a)
    if d == 1: return _gword(gb is None and ga or ga, "daughter", "son", "child") if False else _gword(ga, "daughter", "son", "child")
    if