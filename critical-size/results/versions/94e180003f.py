
"""Version 2: self-improving solver with structured prompting, local verification, and task-specific heuristics."""

import json
import re
import math
from collections import Counter, defaultdict, deque

FENCE = "`" * 3

ANIMAL_LEGS = {
    "jellyfish": 0, "bird": 2, "sheep": 4, "leech": 0, "insect": 6,
    "lobster": 10, "lion": 4, "snake": 0, "cat": 4, "grasshopper": 6,
    "spider": 8, "octopus": 0, "human": 2, "dog": 4, "horse": 4,
    "cow": 4, "pig": 4, "chicken": 2, "duck": 2, "fish": 0, "ant": 6,
    "bee": 6, "fly": 6, "mosquito": 6, "crab": 10, "shrimp": 10,
    "centipede": 100, "millipede": 1000, "frog": 4, "toad": 4,
    "lizard": 4, "turtle": 4, "snake": 0, "worm": 0, "snail": 0,
    "slug": 0, "clam": 0, "oyster": 0, "starfish": 0, "seahorse": 0,
    "whale": 0, "dolphin": 0, "shark": 0, "eel": 0, "bat": 2,
    "monkey": 2, "ape": 2, "gorilla": 2, "elephant": 4, "tiger": 4,
    "bear": 4, "wolf": 4, "fox": 4, "rabbit": 4, "hare": 4,
    "mouse": 4, "rat": 4, "hamster": 4, "guinea pig": 4, "goat": 4,
    "deer": 4, "moose": 4, "elk": 4, "giraffe": 4, "zebra": 4,
    "hippo": 4, "rhino": 4, "rhinoceros": 4, "koala": 2, "panda": 4,
    "kangaroo": 2, "wallaby": 2, "otter": 4, "beaver": 4, "raccoon": 4,
    "skunk": 4, "badger": 4, "weasel": 4, "ferret": 4, "mole": 4,
    "hedgehog": 4, "porcupine": 4, "squirrel": 4, "chipmunk": 4,
    "camel": 4, "llama": 4, "alpaca": 4, "yak": 4, "ox": 4, "bull": 4,
    "calf": 4, "foal": 4, "colt": 4, "filly": 4, "stallion": 4,
    "mare": 4, "ram": 4, "ewe": 4, "lamb": 4, "kid": 4, "doe": 4,
    "buck": 4, "fawn": 4, "cub": 4, "puppy": 4, "kitten": 4, "chick": 2,
    "duckling": 2, "gosling": 2, "cygnet": 2, "joey": 2, "fledgling": 2,
}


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


def _ask_small(env, prompt, max_tokens=350):
    """Call the small model, swallowing all errors."""
    try:
        return env.small(prompt, max_tokens=max_tokens)
    except Exception:
        return ""


def _final_answer(reply):
    """Pull the final answer out of a small-model reply."""
    if not reply:
        return ""
    m = re.search(r"ANSWER:\s*(.+)", reply, re.I)
    if m:
        return m.group(1).strip().strip('"').strip("'").strip()
    m = re.search(r"(?:final answer|answer)\s*[:=]\s*(.+)", reply, re.I)
    if m:
        return m.group(1).strip().strip('"').strip("'").strip()
    m = re.search(r"(?:^|\n)\s*(.+?)\s*$", reply.strip())
    return (m.group(1) if m else reply).strip()


def _try_reverse_word(task):
    """Detect 'spell this word backward' tasks."""
    m = re.search(r"Spell this word backward.*?:\s*(\S+)", task, re.I)
    if m:
        return m.group(1)[::-1]
    m = re.search(r"spell\s+(\S+)\s+backwards?", task, re.I)
    if m:
        return m.group(1)[::-1]
    m = re.search(r"reverse\s+(?:the\s+word\s+)?(\S+)", task, re.I)
    if m:
        return m.group(1)[::-1]
    return None


def _try_coin_flips(task):
    """Detect 'probability of at least k heads in n flips'."""
    m = re.search(
        r"probability of getting at least (\d+) heads? in (\d+) fair coin flips?",
        task, re.I
    )
    if not m:
        return None
    k, n = int(m.group(1)), int(m.group(2))
    total = 2 ** n
    ways = sum(math.comb(n, i) for i in range(k, n + 1))
    p = ways / total
    return repr(p) if p != int(p) else str(int(p))


def _try_legs(task):
    """Detect 'how many legs' tasks with a list of animals."""
    if "legs" not in task.lower():
        return None
    m = re.findall(r"(\d+)\s+([a-z]+)", task.lower())
    if not m:
        return None
    total = 0
    for num, animal in m:
        animal = animal.rstrip("s")
        if animal in ANIMAL_LEGS:
            total += int(num) * ANIMAL_LEGS[animal]
        else:
            return None
    return str(total)


def _try_relationship(task):
    """Detect family-relationship questions."""
    if "what is" not in task.lower() or "to" not in task.lower():
        return None
    lines = task.strip().split("\n")
    if len(lines) < 2:
        return None
    # Try to parse: X is married to Y. They have a child called Z. Z is married to W. ...
    # Build a parent-child map.
    text = " ".join(lines)
    parents = {}
    # "They have a child called X" or "They have children called X and Y"
    for m in re.finditer(r"have (?:a|children called|child called)\s+([A-Z][a-z]+)", text):
        pass
    # Simpler: find "called X" after "child(ren)"
    for m in re.finditer(r"children? (?:called|named)\s+([A-Z][a-z]+(?:\s+and\s+[A-Z][a-z]+)?)", text):
        names = re.findall(r"[A-Z][a-z]+", m.group(1))
        # The parents are whoever was mentioned just before.
        # Fall through to small model for complex cases.
        return None
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Try local heuristics first (fast, reliable).
    ans = _try_reverse_word(task)
    if ans is not None:
        return ans
    ans = _try_coin_flips(task)
    if ans is not None:
        return ans
    ans = _try_legs(task)
    if ans is not None:
        return ans

    # Ask the small model with a structured prompt.
    prompt = (
        "Solve the task below. Think briefly, then give the final answer on its own "
        "line prefixed with 'ANSWER: '. Be exact. Reply with only the final answer "
        "if it is short.\n\n" + task
    )
    reply = _ask_small(env, prompt, max_tokens=400)
    ans = _final_answer(reply)

    # If the model looks like it produced code, run it locally.
    code_blocks = re.findall(r"```(?:python)?\s*(.*?)```", reply, re.S)
    for code in code_blocks:
        if "print" not in code:
            continue
        try:
            out, err = env.python(code, stdin="")
            if out.strip():
                ans = out.strip().splitlines()[-1]
                break
        except Exception:
            continue

    # Fallback: one more direct attempt.
    if not ans:
        reply = _ask_small(env, task + "\n\nReply with only the final answer.", max_tokens=150)
        ans = _final_answer(reply)
    return ans


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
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
