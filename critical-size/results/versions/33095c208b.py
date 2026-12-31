
"""Version 2: solve() adds deterministic fast paths for common task families
(hex arithmetic, base conversion, binomial probability, animal legs, list
reversal), then falls back to the model-writes-a-program loop, then to asking
the model directly. Output cleaning is more careful (hex answers preserved,
floats formatted to 10 decimals)."""

import re
import math
from fractions import Fraction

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


def get_code(reply):
    """Extract a runnable Python program from a model reply, or None."""
    for marker in (FENCE + "python", FENCE):
        if marker in reply:
            for seg in reply.split(marker)[1:]:
                block = seg.split(FENCE, 1)[0]
                try:
                    compile(block, "prog.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def clean_output(text):
    """Reduce program stdout to the most likely final answer string."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    for pref in ("Answer:", "answer:", "ANSWER:", "Final answer:", "final answer:",
                 "The answer is", "the answer is", "Result:", "Output:"):
        if ans.startswith(pref):
            ans = ans[len(pref):].strip()
    ans = ans.strip().strip("`").strip()
    return ans


# ---------------- deterministic fast paths ----------------

def fast_hex_expr(task):
    """Evaluate an arithmetic expression of hex literals, answer in hex."""
    if "0x" not in task.lower():
        return None
    wants_hex = bool(re.search(r"hex(adecimal)?", task, re.I))
    if not wants_hex:
        return None
    # take the last line that looks like a pure arithmetic expression
    for line in reversed(task.strip().splitlines()):
        s = line.strip().rstrip(".")
        if "0x" not in s.lower():
            continue
        if re.fullmatch(r"[0-9a-fA-FxX+\-*/%()<>&|^~ ]+", s):
            try:
                val = eval(s, {"__builtins__": {}}, {})
                if isinstance(val, bool):
                    val = int(val)
                if isinstance(val, float) and val.is_integer():
                    val = int(val)
                if isinstance(val, int):
                    return hex(val)
            except Exception:
                continue
    return None


def fast_base_convert(task):
    m = re.search(r"base[- ]?\(?(\d+)\)?\s*number\s+([0-9a-z]+)\s*to\s*base[- ]?\(?(\d+)\)?", task, re.I)
    if not m:
        m = re.search(r"convert.*?base[- ]?(\d+).*?(\d+|[0-9a-z]+).*?base[- ]?(\d+)", task, re.I)
        if not m:
            return None
    src_b = int(m.group(1)); num = m.group(2).strip(); dst_b = int(m.group(3))
    if not (2 <= src_b <= 36 and 2 <= dst_b <= 36):
        return None
    try:
        val = int(num, src_b)
    except ValueError:
        return None
    if dst_b == 10:
        return str(val)
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = val < 0
    val = abs(val)
    out = ""
    while val:
        out = digits[val % dst_b] + out
        val //= dst_b
    if not out:
        out = "0"
    return ("-" if neg else "") + out


def fast_probability(task):
    m = re.search(r"exactly\s+(\d+)\s+heads?\s+in\s+(\d+)\s+fair\s+coin\s+flips?", task, re.I)
    if not m:
        return None
    k = int(m.group(1)); n = int(m.group(2))
    p = math.comb(n, k) * (0.5 ** n)
    return ("%.10f" % p).rstrip("0")


def fast_legs(task):
    if "legs" not in task.lower():
        return None
    legs = {
        "sheep": 4, "lambs": 4, "cow": 4, "cows": 4, "cattle": 4, "pig": 4, "pigs": 4,
        "horse": 4, "horses": 4, "tiger": 4, "tigers": 4, "lion": 4, "lions": 4,
        "deer": 4, "deers": 4, "goat": 4, "goats": 4, "dog": 4, "dogs": 4,
        "cat": 4, "cats": 4, "bear": 4, "bears": 4, "fox": 4, "foxes": 4,
        "wolf": 4, "wolves": 4, "mouse": 4, "mice": 4, "rat": 4, "rats": 4,
        "rabbit": 4, "rabbits": 4, "elephant": 4, "elephants": 4, "giraffe": 4,
        "zebra": 4, "donkey": 4, "camel": 4, "llama": 4, "monkey": 4,
        "chicken": 2, "chickens": 2, "bird": 2, "birds": 2, "duck": 2, "ducks": 2,
        "goose": 2, "geese": 2, "owl": 2, "owls": 2, "penguin": 2, "penguins": 2,
        "human": 2, "humans": 2, "person": 2, "people": 2, "ostrich": 2,
        "butterfly": 6, "butterflys": 6, "butterflies": 6, "bee": 6, "bees": 6,
        "insect": 6, "insects": 6, "ant": 6, "ants": 6, "spider": 8, "spiders": 8,
        "octopus": 8, "octopuses": 8, "crab": 8, "crabs": 8,
        "fish": 0, "fishes": 0, "snake": 0, "snakes": 0, "slug": 0, "slugs": 0,
        "sea slug": 0, "sea slugs": 0, "worm": 0, "worms": 0, "snail": 0,
        "snails": 0, "dolphin": 0, "dolphins": 0, "whale": 0, "whales": 0,
        "seal": 0, "seals": 0, "shark": 0, "sharks": 0,
    }
    total = 0
    seen = False
    for m in re.finditer(r"(\d+)\s+([a-z][a-z ]*?)s?(?=[,\s]|$)", task.lower()):
        n = int(m.group(1))
        name = m.group(2).strip()
        for cand in (name, name + "s", name + "es"):
            if cand in legs:
                total += n * legs[cand]
                seen = True
                break
    return str(total) if seen else None


def fast_reverse_words(task):
    m = re.search(r"reverse this list of words:\s*(.+)", task, re.I)
    if not m:
        return None
    words = [w.strip() for w in m.group(1).split(",") if w.strip()]
    if not words:
        return None
    return ", ".join(reversed(words))


def fast_paths(task):
    for fn in (fast_hex_expr, fast_base_convert, fast_probability,
               fast_legs, fast_reverse_words):
        try:
            ans = fn(task)
        except Exception:
            ans = None
        if ans is not None:
            return ans
    return None


# ---------------- main solve ----------------

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    fast = fast_paths(task)
    if fast is not None:
        return fast

    base = (
        "Write a complete Python 3 program (standard library only) that computes the "
        "answer to the task below and prints the final answer.\n"
        "Rules:\n"
        "- Do not read input; hard-code the data from the task.\n"
        "- The program must print ONLY the final answer on its last line: no labels, "
        "no explanation, no extra text.\n"
        "- Use the exact output format the task requests (e.g. if it asks for a "
        "comma-separated list, print items separated by ', ' with no brackets or quotes).\n"
        "- If the answer is a float, print it rounded to 10 decimal places; if it is a "
        "whole number, print it as an integer.\n"
        "- Compute the answer with code (math, itertools, re, fractions, etc.); do not "
        "just print a guessed value.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in one " + FENCE + "python code block."
    )
    last_err = ""
    for attempt in range(2):
        prompt = base
        if attempt:
            prompt = (base + "\n\nYour previous program failed. Error:\n" + last_err +
                      "\nWrite a corrected, simpler program. Double-check the output format.")
        code = get_code(env.small(prompt, max_tokens=400))
        if code:
            try:
                r = env.python(code)
            except Exception as e:
                last_err = "env.python failed: " + str(e)[:200]
                continue
            out = (r.get("stdout") or "").strip()
            if out:
                ans = clean_output(out)
                if ans:
                    return ans
            last_err = ((r.get("stderr") or "empty stdout"))[:300]
        else:
            last_err = "reply contained no runnable Python code"
    # Fallback: ask the small model directly for the answer.
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            max_tokens=150,
        )
        ans = clean_output(direct)
        if ans:
            return ans
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    history = ""
    for h in report.get("history", [])[-3:]:
        history += "\n- attempt score " + str(h.get("score")) + " accepted=" + str(h.get("accepted"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method, not just the listed cases.\n"
        "Current strategy: solve() first tries deterministic fast paths for common task "
        "families (hex arithmetic, base conversion, binomial probability, counting animal "
        "legs, reversing a word list), then asks the small model to write a Python program "
        "that computes the answer, runs it with env.python, retries once on failure, then "
        "falls back to asking the small model directly. Keep what works; fix what fails. "
        "You may add more fast paths or improve the prompts and output cleaning.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
