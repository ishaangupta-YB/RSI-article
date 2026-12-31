
"""Version 2, self-improved. solve() uses exact local handlers for common task
families (Caesar, dice odds, list reversal, leg counting) and falls back to
small-model-generated Python programs, then to the small model directly."""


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


def _extract_code(reply):
    """Pull a python code block out of a small-model reply."""
    if FENCE + "python" in reply:
        part = reply.split(FENCE + "python", 1)[1]
    elif FENCE in reply:
        part = reply.split(FENCE, 1)[1]
    else:
        return None
    return part.split(FENCE, 1)[0]


def _run_code(code):
    """Run code, return the last non-empty stdout line or None."""
    try:
        r = env_python(code)
        out = (r.get("stdout") or "").strip()
        if not out:
            return None
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        return lines[-1] if lines else None
    except Exception:
        return None


# env.python is injected below by solve() into a module-level shim.
def env_python(code):
    raise NotImplementedError


# ---------------- exact local handlers (no small-model calls) ----------------

_COMMON_WORDS = ["THE", "AND", "THAT", "WITH", "HAVE", "FOR", "ARE", "IN", "OF",
                 "TO", "IS", "IT", "WE", "NOT", "YOU", "NEW", "WONDERFUL"]


def _try_caesar(task):
    if "caesar" not in task.lower():
        return None
    m = re.search(r'cipher text\s*:\s*(.+)', task, re.I)
    if not m:
        return None
    text = m.group(1)
    # Cut at the instruction that follows the ciphertext.
    text = re.split(r'\.\s*(?:Provide|What|Please|Decrypt|Your)', text)[0]
    text = text.strip().strip('"').strip()
    if not text:
        return None
    best, best_score = None, -1
    for shift in range(26):
        out = []
        for ch in text:
            if 'A' <= ch <= 'Z':
                out.append(chr((ord(ch) - 65 - shift) % 26 + 65))
            elif 'a' <= ch <= 'z':
                out.append(chr((ord(ch) - 97 - shift) % 26 + 97))
            else:
                out.append(ch)
        cand = "".join(out)
        words = re.findall(r"[A-Za-z]+", cand)
        score = sum(1 for w in words if w.upper() in _COMMON_WORDS)
        if score > best_score:
            best, best_score = cand, score
    return best


def _try_dice(task):
    t = task.lower()
    if "d20" not in t and not re.search(r'\b\d+\s*d\s*\d+', t):
        return None
    if "odd" not in t and "probab" not in t:
        return None
    dice = [(int(a), int(b)) for a, b in re.findall(r'(\d+)\s*d\s*(\d+)', task, re.I)]
    if not dice:
        return None
    m = re.search(r'rolling\s+(?:a\s+)?(\d+)\s+or\s+(higher|more|less|lower|greater)', t)
    if not m:
        m = re.search(r'sum\s+of\s+(\d+)\s+or\s+(higher|more|less|lower)', t)
    if not m:
        return None
    threshold, direction = int(m.group(1)), m.group(2)
    total, hits = 1, 0
    sums = {0: 1}
    for n, faces in dice:
        new = {}
        for s, c in sums.items():
            for f in range(1, faces + 1):
                new[s + f] = new.get(s + f, 0) + c
        sums = new
    total = sum(sums.values())
    if direction in ("higher", "more", "greater"):
        hits = sum(c for s, c in sums.items() if s >= threshold)
    else:
        hits = sum(c for s, c in sums.items() if s <= threshold)
    if total == 0:
        return None
    g = math.gcd(hits, total)
    return "%d/%d" % (hits // g, total // g)


_LEGS = {
    "snake": 0, "snakes": 0, "worm": 0, "worms": 0, "fish": 0, "fishes": 0,
    "insect": 6, "insects": 6, "ant": 6, "ants": 6, "bee": 6, "bees": 6,
    "butterfly": 6, "butterflys": 6, "butterflies": 6, "firefly": 6,
    "fireflys": 6, "fireflies": 6, "fly": 6, "flies": 6, "beetle": 6,
    "beetles": 6, "spider": 8, "spiders": 8, "octopus": 8, "octopuses": 8,
    "crab": 10, "crabs": 10, "lobster": 10, "lobsters": 10, "scorpion": 8,
    "scorpions": 8, "centipede": 100,
    "cow": 4, "cows": 4, "cat": 4, "cats": 4, "dog": 4, "dogs": 4,
    "horse": 4, "horses": 4, "pig": 4, "pigs": 4, "sheep": 4, "goat": 4,
    "goats": 4, "mouse": 4, "mice": 4, "rabbit": 4, "rabbits": 4,
    "bear": 4, "bears": 4, "lion": 4, "lions": 4, "tiger": 4, "tigers": 4,
    "elephant": 4, "elephants": 4, "deer": 4, "fox": 4, "foxes": 4,
    "duck": 2, "ducks": 2, "chicken": 2, "chickens": 2, "hen": 2, "hens": 2,
    "bird": 2, "birds": 2, "owl": 2, "owls": 2, "penguin": 2, "penguins": 2,
    "human": 2, "humans": 2, "person": 2, "people": 2, "child": 2, "children": 2,
    "monkey": 2, "monkeys": 2, "ape": 2, "apes": 2, "kangaroo": 2, "kangaroos": 2,
}


def _try_legs(task):
    t = task.lower()
    if "how many legs" not in t:
        return None
    total = 0
    found = False
    for num, word in re.findall(r'(\d+)\s+([a-z]+?s?)\b', t):
        if word in _LEGS:
            total += int(num) * _LEGS[word]
            found = True
    return str(total) if found else None


def _try_reverse(task):
    m = re.search(r'[Rr]everse this list of words\s*:\s*(.+)', task)
    if not m:
        return None
    items = [w.strip() for w in m.group(1).strip().rstrip('.').split(",") if w.strip()]
    if not items:
        return None
    return ", ".join(reversed(items))


# ---------------- main solve ----------------

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    globals()["env_python"] = env.python

    # 1) Exact local handlers first (free, deterministic).
    for handler in (_try_caesar, _try_dice, _try_legs, _try_reverse):
        try:
            ans = handler(task)
        except Exception:
            ans = None
        if ans:
            return str(ans)

    # 2) Ask the small model to write a program that computes the answer.
    code_prompt = (
        "Write a short Python program (standard library only) that solves the task below "
        "and prints ONLY the final answer, nothing else. The program must not read input.\n"
        "Do the actual computation in the program (do not just hardcode a guessed number) — "
        "for example use int(x, base), bin/hex/format, fractions, itertools, re, math, or "
        "plain arithmetic. If the task needs facts (how many legs an animal has, what a word "
        "means), encode those facts as data in the program.\n"
        "Print the answer in exactly the format the task requests (e.g. if it asks for a "
        "comma-separated list, print it that way).\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with one " + FENCE + "python code block containing the complete program."
    )
    for temp in (0.0, 0.3):
        try:
            reply = env.small(code_prompt, temperature=temp, max_tokens=400)
        except Exception:
            reply = ""
        code = _extract_code(reply)
        if code:
            try:
                compile(code, "task.py", "exec")
            except Exception:
                code = None
        if code:
            out = _run_code(code)
            if out is not None:
                return out

    # 3) Ask the small model directly for the answer.
    try:
        ans = env.small(task + "\n\nReply with only the final answer, nothing else.",
                        temperature=0.0, max_tokens=400)
    except Exception:
        ans = ""
    ans = ans.strip()
    if ans:
        return ans

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    history = ""
    for h in report.get("history", [])[-3:]:
        history += "\nEARLIER ATTEMPT score " + str(h.get("score")) + " accepted=" + str(h.get("accepted"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Key ideas that work: (1) solve() first runs deterministic local Python handlers for common task families "
        "(Caesar cipher brute force, dice probability enumeration, counting animal legs from a lookup table, "
        "reversing a comma-separated word list) — these need no model calls and are exact. "
        "(2) Otherwise it asks the small model to WRITE A PYTHON PROGRAM that computes the answer, runs it with "
        "env.python, and uses its output; then falls back to asking the small model directly. "
        "env.small is unreliable at arithmetic and spelling; env.python is exact. Keep the small-call budget (max 3 per task).\n"
        "Add more general handlers or better prompts if the failures below suggest them, but keep the method general.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
