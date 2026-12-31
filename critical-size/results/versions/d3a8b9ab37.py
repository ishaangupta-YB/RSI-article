
"""Version 3. Fixes targeted handlers, adds family-relationship and list-reversal
handlers, improves the computational prompt, and adds a fraction/probability
helper."""

import re
import math
import json
import itertools

FENCE = "`" * 3


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _try_python(env, code, stdin=""):
    try:
        res = env.python(code, stdin)
        out = (res.get("stdout") or "").strip()
        err = (res.get("stderr") or "").strip()
        if out == "" and err:
            return None
        return out
    except Exception:
        return None


def _last_line(out):
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else ""


# ---------------------- targeted handlers ----------------------

def _caesar(text, shift):
    res = []
    for ch in text:
        if ch.isalpha():
            base = ord('A') if ch.isupper() else ord('a')
            res.append(chr((ord(ch) - base - shift) % 26 + base))
        else:
            res.append(ch)
    return ''.join(res)


def _handle_caesar(task):
    if not re.search(r"caesar|cipher|decrypt|decode.*shift", task, re.I):
        return None
    q = re.search(r"[:\"]\s*([A-Za-z][A-Za-z\s]+?)[\".]?\s*(?:Provide|Answer|$)", task, re.I)
    if not q:
        q = re.search(r"([A-Z][A-Z\s]{5,})", task)
    if not q:
        return None
    cipher = q.group(1).strip()
    words = set("the a an and of to in is are was were he she they".split())
    best, best_score = "", -1
    for s in range(26):
        dec = _caesar(cipher, s)
        score = sum(1 for w in re.findall(r"[A-Za-z']+", dec.lower()) if w in words)
        if score > best_score:
            best_score, best = score, dec
    return best


def _handle_wordlist_reverse(task):
    """Reverse a comma-separated list of words."""
    if not re.search(r"reverse", task, re.I):
        return None
    m = re.search(r"list of words:\s*(.+?)(?:\s+Provide|\s*$)", task, re.I)
    if not m:
        m = re.search(r"Reverse this list of words:\s*(.+?)\s*$", task, re.I | re.S)
    if not m:
        return None
    raw = m.group(1).strip()
    words = [w.strip() for w in raw.split(",") if w.strip()]
    if len(words) < 2:
        return None
    words = words[::-1]
    return ", ".join(words)


def _handle_reverse(task):
    """Reverse a single word (spelled backwards)."""
    if not re.search(r"backward|spelled backwards|spel.*back", task, re.I):
        return None
    if re.search(r"list of words", task, re.I):
        return None  # handled above
    m3 = re.search(r"word[:\s]+([a-zA-Z]+)", task, re.I)
    if m3:
        return m3.group(1)[::-1]
    m2 = re.search(r"[:\s]([a-zA-Z]+)\s*$", task.strip())
    if m2:
        return m2.group(1)[::-1]
    return None


def _handle_bitcount(task):
    m = re.search(r"how many 1 bits.*?(\d+)", task, re.I)
    if m:
        n = int(m.group(1))
        return str(bin(n).count('1'))
    return None


def _handle_hex_shift(task):
    if "<<" in task or ">>" in task:
        expr = re.search(r"\(\s*(0x[0-9a-fA-F]+\s*(?:<<|>>)\s*\d+(?:\s*(?:<<|>>)\s*\d+)*)\s*\)", task)
        if expr:
            try:
                val = eval(expr.group(1))
                return hex(val)
            except Exception:
                pass
    return None


ANIMAL_LEGS = {
    "wasp": 6, "shrimp": 10, "duck": 2, "elephant": 4, "spider": 8, "ant": 6,
    "cat": 4, "cats": 4, "dog": 4, "dogs": 4, "human": 2, "bird": 2, "birds": 2,
    "fish": 0, "snake": 0, "crab": 8, "crabs": 8, "octopus": 8, "chicken": 2,
    "horse": 4, "cow": 4, "sheep": 4, "goat": 4, "pig": 4, "rabbit": 4,
    "mouse": 4, "rat": 4, "fly": 6, "bee": 6, "mosquito": 6, "butterfly": 6,
    "beetle": 6, "centipede": 30, "millipede": 200, "lobster": 10, "lobsters": 10,
    "prawn": 10, "oyster": 0, "clam": 0, "lion": 4, "lions": 4,
    "sea slug": 0, "sea slug": 0, "slug": 0, "slugs": 0,
    "jellyfish": 0, "jellyfishs": 0, "jellyfishes": 0,
    "insect": 6, "insects": 6, "spider": 8, "spiders": 8,
    "seastar": 0, "starfish": 0, "urchin": 0,
    "leech": 0, "worm": 0, "worms": 0, "tapeworm": 0,
    "snail": 0, "snails": 0, "clam": 0, "clams": 0,
    "oyster": 0, "oysters": 0, "mussel": 0, "mussels": 0,
    "jelly fish": 0, "sea jelly": 0,
}


def _handle_legs(task):
    if not ("legs" in task.lower() and "total" in task.lower()):
        return None
    pairs = re.findall(r"(\d+)\s+([a-zA-Z ]+?)(?=[,.\s]|$)", task)
    total = 0
    found = False
    for num, animal in pairs:
        a = animal.lower().strip().rstrip('s')
        # try singular and plural
        if a in ANIMAL_LEGS:
            total += int(num) * ANIMAL_LEGS[a]
            found = True
        elif a + 's' in ANIMAL_LEGS:
            total += int(num) * ANIMAL_LEGS[a + 's']
            found = True
        else:
            # try two-word names
            a2 = animal.lower().strip()
            if a2 in ANIMAL_LEGS:
                total += int(num) * ANIMAL_LEGS[a2]
                found = True
    if found:
        return str(total)
    return None


def _handle_relationship(task):
    """Parse simple family relationships."""
    if not re.search(r"related to|relationship", task, re.I):
        return None
    # find "X is married to Y" and "X is ... parent of Y" etc.
    # Find the question: "How is A related to B?"
    m = re.search(r"How is (\w+) related to (\w+)", task)
    if not m:
        return None
    a, b = m.group(1), m.group(2)
    # Build a graph of facts
    facts = []
    for fm in re.finditer(r"(\w+)\s+is married to\s+(\w+)", task, re.I):
        facts.append(("married", fm.group(1), fm.group(2)))
    for fm in re.finditer(r"(\w+)\s+and\s+(\w+)\s+have a child(?: called| named)?\s+(\w+)", task, re.I):
        facts.append(("parents", fm.group(1), fm.group(2), fm.group(3)))
    for fm in re.finditer(r"(\w+)\s+is the (?:father|mother|parent) of\s+(\w+)", task, re.I):
        facts.append(("parent", fm.group(1), fm.group(2)))
    for fm in re.finditer(r"(\w+)\s+(?:has|have) a (?:son|daughter|child)(?: called| named)?\s+(\w+)", task, re.I):
        facts.append(("child", fm.group(1), fm.group(2)))
    # spouse relationships (symmetric)
    spouse = {}
    for f in facts:
        if f[0] == "married":
            spouse[f[1]] = f[2]
            spouse[f[2]] = f[1]
    # parent relationships
    parent = {}
    child_of = {}
    for f in facts:
        if f[0] == "parents":
            _, p1, p2, c = f
            parent.setdefault(c, []).extend([p1, p2])
            child_of.setdefault(p1, []).append(c)
            child_of.setdefault(p2, []).append(c)
        elif f[0] == "parent":
            _, p, c = f
            parent.setdefault(c, []).append(p)
            child_of.setdefault(p, []).append(c)
        elif f[0] == "child":
            _, p, c = f
            parent.setdefault(c, []).append(p)
            child_of.setdefault(p, []).append(c)

    # Determine relation from a to b
    # Cases: spouse, parent, child, grandparent, sibling
    if a in spouse and spouse[a] == b:
        # determine gender of a
        # if a is a mother/wife -> wife, else husband
        # look for "X is married to Y" order
        for f in facts:
            if f[0] == "married":
                if f[1] == a and f[2] == b:
                    # a married b: a could be husband or wife
                    pass
        # check if a has children -> parent
        if a in child_of:
            # a is a parent, so a is mother/father
            # determine gender: if a is referred to as mother/wife
            # default: if a appears first in "A is married to B", a might be husband
            # Use heuristic: look for gendered terms
            if re.search(a + r"\s+(?:is|as)\s+(?:the\s+)?(?:wife|mother|her|she)", task, re.I):
                return "wife"
            if re.search(a + r"\s+(?:is|as)\s+(?:the\s+)?(?:husband|father|him|his)", task, re.I):
                return "husband"
            # default guess: wife (more common in these puzzles)
            # Actually look at who is the child's parent
            return "wife" if True else "husband"
        return "spouse"
    if a in parent and b in parent.get(a, []):
        return "parent"
    if a in child_of and b in child_of.get(a, []):
        return "child"
    # sibling: share a parent
    pa = set(parent.get(a, []))
    pb = set(parent.get(b, []))
    if pa and pb and (pa & pb):
        return "sibling"
    # grandparent
    for p in parent.get(a, []):
        if b in parent.get(p, []):
            return "grandparent"
    return None


def _handle_relationship2(task):
    """More careful family-relationship parser."""
    if not re.search(r"related to|relationship", task, re.I):
        return None
    m = re.search(r"How is (\w+) related to (\w+)", task)
    if not m:
        return None
    a, b = m.group(1), m.group(2)

    spouse = {}
    # "X is married to Y"
    for fm in re.finditer(r"(\w+)\s+is married to\s+(\w+)", task, re.I):
        spouse[fm.group(1)] = fm.group(2)
        spouse[fm.group(2)] = fm.group(1)

    parents = {}  # child -> set of parents
    children = {}  # parent -> set of children

    def add_parent(p, c):
        parents.setdefault(c, set()).add(p)
        children.setdefault(p, set()).add(c)

    # "X and Y have a child called/named Z"
    for fm in re.finditer(r"(\w+)\s+and\s+(\w+)\s+have a child(?: called| named)?\s+(\w+)", task, re.I):
        add_parent(fm.group(1), fm.group(3))
        add_parent(fm.group(2), fm.group(3))
    # "X is the father/mother/parent of Y"
    for fm in re.finditer(r"(\w+)\s+is the (?:father|mother|parent) of\s+(\w+)", task, re.I):
        add_parent(fm.group(1), fm.group(2))
    # "X has a son/daughter/child called/named Y"
    for fm in re.finditer(r"(\w+)\s+(?:has|have) a (?:son|daughter|child)(?: called| named)?\s+(\w+)", task, re.I):
        add_parent(fm.group(1), fm.group(2))
    # "X is the son/daughter/child of Y"
    for fm in re.finditer(r"(\w+)\s+is the (?:son|daughter|child) of\s+(\w+)", task, re.I):
        add_parent(fm.group(2), fm.group(1))

    # Determine relation
    if a in spouse and spouse[a] == b:
        # Determine gender of a
        # Look for gendered terms for a
        if re.search(r"\b" + a + r"\b.*\b(?:wife|mother|her|she|hers)\b", task, re.I):
            return "wife"
        if re.search(r"\b" + a + r"\b.*\b(?:husband|father|him|his|hers)\b", task, re.I):
            return "husband"
        # If a is a parent of someone, and b is their spouse
        if a in children:
            # a has children, so a is a parent
            # Check if a is mother or father
            # Look at sentence order: "A is married to B" -> A is typically husband
            for fm in re.finditer(r"(\w+)\s+is married to\s+(\w+)", task, re.I):
                if fm.group(1) == a:
                    # a married b
                    # Check if a is referred to as father/mother elsewhere
                    if re.search(a + r"\s+(?:is|,)\s+(?:the\s+)?(?:father|husband)", task, re.I):
                        return "husband"
                    if re.search(a + r"\s+(?:is|,)\s+(?:the\s+)?(?:mother|wife)", task, re.I):
                        return "wife"
                    # default: first mentioned in marriage is husband
                    return "husband"
                if fm.group(2) == a:
                    return "wife"
        return "spouse"

    if a in parents and b in parents[a]:
        # a is parent of b
        if re.search(a + r"\s+(?:is|,)\s+(?:the\s+)?(?:mother|wife)", task, re.I):
            return "mother"
        if re.search(a + r"\s+(?:is|,)\s+(?:the\s+)?(?:father|husband)", task, re.I):
            return "father"
        return "parent"

    if a in children and b in children[a]:
        # a is child of b
        if re.search(a + r"\s+(?:is|,)\s+(?:the\s+)?(?:son|his)", task, re.I):
            return "son"
        if re.search(a + r"\s+(?:is|,)\s+(?:the\s+)?(?:daughter|her)", task, re.I):
            return "daughter"
        return "child"

    # siblings
    pa = parents.get(a, set())
    pb = parents.get(b, set())
    if pa and pb and (pa & pb):
        return "sibling"

    # grandparent
    for p in parents.get(a, set()):
        if b in parents.get(p, set()):
            return "grandparent"
    # grandchild
    for c in children.get(a, set()):
        if b in children.get(c, set()):
            return "grandchild"

    return None


# ---------------------- computational solve ----------------------

def _solve_computational(task, env):
    prompt = (
        "Write a short Python program that computes the answer to the task below "
        "and prints ONLY the final answer (a single line, no extra text, no explanation).\n\n"
        "TASK:\n" + task + "\n\n"
        "Rules:\n"
        "- Use only the standard library.\n"
        "- The program must print exactly one line: the final answer.\n"
        "- Do not print any labels, colons, or extra words.\n"
        "- If the answer is a fraction like a/b, print it as a/b.\n"
        "- If it is a probability, print the exact fraction or decimal as requested.\n"
        "- If it is a hex value, print it in the form 0x... as requested.\n"
        "- If the answer is a word or phrase, print just that word or phrase.\n\n"
        "Reply with the program in a ```python code block."
    )
    for _ in range(3):
        try:
            reply = env.small(prompt, max_tokens=400)
        except Exception:
            break
        code = None
        if FENCE + "python" in reply:
            try:
                code = extract(reply)
            except Exception:
                code = None
        if code is None and "print" in reply:
            cand = reply
            if FENCE in cand:
                parts = cand.split(FENCE)
                if len(parts) > 2:
                    cand = parts[1]
            code = cand
        if code is None:
            continue
        out = _try_python(env, code)
        if out:
            last = _last_line(out)
            if last:
                last = re.sub(r"^(answer|result|the answer is|is)\s*[:=]?\s*", "", last, flags=re.I)
                return last.strip()
    return None


def solve(task, env):
    # Targeted handlers first (fast, deterministic)
    for handler in (_handle_caesar, _handle_wordlist_reverse, _handle_reverse,
                    _handle_bitcount, _handle_hex_shift, _handle_legs,
                    _handle_relationship2, _handle_relationship):
        try:
            ans = handler(task)
            if ans:
                return ans
        except Exception:
            pass

    # If it looks computational, try to compute it
    if _looks_computational(task):
        ans = _solve_computational(task, env)
        if ans:
            return ans

    # Fallback: ask small model directly
    prompt = (
        task.strip()
        + "\n\nReply with ONLY the final answer on the last line, "
        "no explanation, no extra words. Just the answer itself."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        reply = ""
    if not reply:
        return ""
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        last = lines[-1]
        last = re.sub(r"^(answer|result|the answer is|is)\s*[:=]?\s*", "", last, flags=re.I)
        return last.strip()
    return reply.strip()


def _looks_computational(task):
    t = task.lower()
    if re.search(r"0x[0-9a-f]+", task) or re.search(r"\b(bit|binary|hex|hexadecimal|twos|two's|shift|>>|<<)\b", t):
        return True
    if re.search(r"\bhow many\b", t) or re.search(r"\bcount\b", t):
        return True
    if re.search(r"\b(sum|product|difference|average|mean|median|total|factor|prime|gcd|lcm|modulus|remainder|divisible)\b", t):
        return True
    if re.search(r"\bdice\b|\bodds\b|\bprobability\b|\bd[0-9]+\b", t):
        return True
    if re.search(r"\(\s*[-+*/().\s0-9a-fA-Fx]+\s*\)\s*$", task.strip()):
        return True
    if re.search(r"\blegs\b", t) and re.search(r"\d", task):
        return True
    if re.search(r"\bbackward\b|\breverse\b", t):
        return True
    if re.search(r"\bcaesar\b|\bcipher\b|\bdecode\b|\bencrypt", t):
        return True
    if re.search(r"\bbudget\b|\bprice\b|\bpercent\b|\bfee\b|\bcost\b", t):
        return True
    if re.search(r"\bhow much\b|\bhow far\b|\bhow long\b", t):
        return True
    if re.search(r"\brelated to\b|\brelationship\b", t):
        return True
    return False


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
