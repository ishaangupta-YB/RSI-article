
"""Version 2: solve() combines hand-written algorithmic solvers for common task
shapes (reversing/sorting word lists, counting animal legs, Caesar ciphers,
alternating binary strings) with generated-program execution and a direct-answer
fallback. improve() trial-tests the candidate before accepting it."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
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


def _code_block(reply):
    """Pull Python source out of a model reply: prefer a fenced block, else the whole text."""
    if FENCE + "python" in reply:
        part = reply.split(FENCE + "python", 1)[1]
        return part.split(FENCE, 1)[0].strip()
    if FENCE in reply:
        part = reply.split(FENCE, 1)[1]
        return part.split(FENCE, 1)[0].strip()
    return reply.strip()


def _clean(text):
    """Trim a direct answer down to something comparable."""
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else text.strip()


_LEGS = {
    "snake": 0, "snakes": 0, "worm": 0, "worms": 0, "fish": 0,
    "insect": 6, "insects": 6, "ant": 6, "ants": 6, "bee": 6, "bees": 6,
    "butterfly": 6, "butterflys": 6, "butterflies": 6, "fly": 6, "flies": 6,
    "firefly": 6, "fireflys": 6, "fireflies": 6, "beetle": 6, "beetles": 6,
    "spider": 8, "spiders": 8, "crab": 10, "crabs": 10, "lobster": 10,
    "lobsters": 10, "octopus": 8, "octopuses": 8, "scorpion": 8, "scorpions": 8,
    "cow": 4, "cows": 4, "cat": 4, "cats": 4, "dog": 4, "dogs": 4,
    "horse": 4, "horses": 4, "pig": 4, "pigs": 4, "sheep": 4, "goat": 4,
    "goats": 4, "rabbit": 4, "rabbits": 4, "mouse": 4, "mice": 4, "rat": 4,
    "rats": 4, "frog": 4, "frogs": 4, "deer": 4, "lion": 4, "lions": 4,
    "tiger": 4, "tigers": 4, "elephant": 4, "elephants": 4, "bear": 4,
    "bears": 4, "fox": 4, "foxes": 4, "wolf": 4, "wolves": 4,
    "duck": 2, "ducks": 2, "chicken": 2, "chickens": 2, "bird": 2,
    "birds": 2, "human": 2, "humans": 2, "person": 2, "people": 2,
    "penguin": 2, "penguins": 2, "ostrich": 2, "ostriches": 2,
}


def _reverse_list(task):
    m = re.search(r"reverse (?:this|the) (?:list|following)", task, re.I)
    if not m:
        return None
    tail = task.split(":", -1)[-1] if ":" in task else task
    tail = task[task.rfind(":") + 1:] if ":" in task else task
    words = [w.strip(" .\n") for w in tail.split(",")]
    words = [w for w in words if w]
    if len(words) < 2:
        return None
    return ", ".join(reversed(words))


def _sort_list(task):
    if not re.search(r"\bsort\b", task, re.I):
        return None
    if ":" not in task:
        return None
    tail = task[task.rfind(":") + 1:]
    words = [w.strip(" .\n") for w in tail.split(",")]
    words = [w for w in words if w]
    if len(words) < 2:
        return None
    return ", ".join(sorted(words))


def _legs(task):
    low = task.lower()
    if "how many legs" not in low:
        return None
    total = 0
    found = False
    for num, word in re.findall(r"(\d+)\s+([a-z]+)", low):
        n = int(num)
        if word in _LEGS:
            total += n * _LEGS[word]
            found = True
        elif word[:-1] in _LEGS:
            total += n * _LEGS[word[:-1]]
            found = True
    return str(total) if found else None


def _caesar(task):
    m = re.search(r"caesar cipher text\s*:\s*(.+)", task, re.I | re.S)
    if not m:
        return None
    text = m.group(1)
    text = re.split(r"\.\s*(?:Provide|Your|Now|Reply)", text)[0].strip()
    if not text:
        return None
    best, best_score = None, -1
    common = [" the ", " and ", " we ", " are ", " for ", " to ", " in ",
              " of ", " is ", " that ", " with "]
    for shift in range(26):
        out = []
        for ch in text:
            if ch.isalpha():
                base = ord("A") if ch.isupper() else ord("a")
                out.append(chr((ord(ch) - base - shift) % 26 + base))
            else:
                out.append(ch)
        dec = "".join(out)
        low = " " + dec.lower() + " "
        score = sum(low.count(" " + w.strip() + " ") * len(w) for w in common)
        if score > best_score:
            best, best_score = dec, score
    return best


def _alternating(task):
    m = re.search(r"alternating\s*(?:binary string|string)?\s*[:\s]*([01]{2,})", task, re.I)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    ones = s.count("1")
    zeros = n - ones
    if n % 2 == 0:
        if ones != zeros:
            return "-1"
    else:
        if abs(ones - zeros) != 1:
            return "-1"
    # Try both target patterns, take the cheaper.
    best = None
    for start in "01":
        t = "".join(start if i % 2 == 0 else ("1" if start == "0" else "0")
                    for i in range(n))
        mism = sum(1 for a, b in zip(s, t) if a != b)
        cand = mism // 2
        if best is None or cand < best:
            best = cand
    return str(best)


def _builtin(task):
    for fn in (_reverse_list, _sort_list, _legs, _caesar, _alternating):
        try:
            ans = fn(task)
        except Exception:
            ans = None
        if ans is not None:
            return ans
    return None


def solve(task, env):
    """Answer one task: builtin solver, then generated program, then direct answer."""
    builtin = _builtin(task)
    if builtin is not None:
        return builtin
    prog_prompt = (
        "You are given a task. Write a short Python 3 program (standard library only) "
        "that computes the answer and prints EXACTLY the final answer and nothing else "
        "using print(). Hard-code any data given in the task. Be careful with arithmetic. "
        "No explanation, no prompts, just the program.\n\nTASK:\n" + task
    )
    code = None
    for attempt in range(2):
        code = _code_block(env.small(prog_prompt, temperature=0.0, max_tokens=400))
        try:
            out = env.python(code)
        except Exception:
            out = {"stdout": "", "stderr": "run failed"}
        answer = (out.get("stdout") or "").strip()
        if answer and not out.get("stderr"):
            return _clean(answer)
        # One retry, showing the model what went wrong.
        prog_prompt = (
            "You are given a task. Write a short Python 3 program (standard library only) "
            "that computes the answer and prints EXACTLY the final answer and nothing else "
            "using print(). Hard-code any data given in the task.\n\nTASK:\n" + task
            + "\n\nA previous attempt produced this program:\n" + code
            + "\n\nIt failed with:\n" + (out.get("stderr") or "no output")
            + "\n\nWrite a corrected, simple program. Reply in one ```python block."
        )
    # Fallback: ask the small model directly for the answer.
    return _clean(env.small(
        task + "\n\nReply with only the final answer, with no explanation.",
        max_tokens=400))


def improve(source, report, env):
    """Write a better version of this file, trial-test it, and keep the best one."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method, not just these examples.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        candidate = extract(env.big(prompt))
    except Exception:
        return source
    try:
        rep2 = env.trial(candidate)
        if rep2["score"] >= report["score"]:
            return candidate
    except Exception:
        # If we cannot trial it, accept the candidate anyway; it may still help.
        return candidate
    return source
