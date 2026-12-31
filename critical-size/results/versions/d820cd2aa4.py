
"""Version 1: Improved with task routing and python execution."""

FENCE = "`" * "python".count("p") * 0 + "`" * 3


def extract(reply):
    """Find the file in a reply."""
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


def try_python_solve(task, env):
    """Try to solve with a python program. Return answer or None."""
    # Letter/character counting
    if "how many times" in task.lower() and ("letter" in task.lower() or "character" in task.lower()):
        try:
            # Extract the text and the target
            import re
            # Find quoted strings
            quotes = re.findall(r'"([^"]*)"', task) + re.findall(r"'([^']*)'", task)
            if len(quotes) >= 2:
                # Find which is the target (short, single char) and which is the text
                target = None
                text = None
                for q in quotes:
                    if len(q) == 1:
                        target = q
                    elif len(q) > 3:
                        text = q
                if target and text:
                    return str(text.count(target))
        except Exception:
            pass

    # Dice probability
    if "dice" in task.lower() and ("odds" in task.lower() or "probability" in task.lower()):
        try:
            import re
            from fractions import Fraction
            # Parse dice notation like 1d20, 2d6
            dice_pattern = re.findall(r'(\d+)d(\d+)', task)
            # Parse target number "35 or higher"
            target_match = re.search(r'(\d+)\s+or\s+(higher|lower|greater)', task, re.I)
            if dice_pattern and target_match:
                target = int(target_match.group(1))
                direction = target_match.group(2).lower()
                
                code = f'''
from itertools import product
from fractions import Fraction
dice = {[int(n) for n, s in dice_pattern]}
sides = {[int(s) for n, s in dice_pattern]}
target = {target}
direction = "{direction}"

total = 1
for s in sides:
    total *= s

count = 0
ranges = [range(1, s+1) for s in sides]
for combo in product(*ranges):
    val = sum(combo)
    if direction in ("higher", "greater") and val >= target:
        count += 1
    elif direction == "lower" and val <= target:
        count += 1

f = Fraction(count, total)
print(f)
'''
                result = env.python(code)
                if result["stdout"]:
                    return result["stdout"].strip()
        except Exception:
            pass

    # Binary string alternating swaps
    if "swap" in task.lower() and "alternat" in task.lower():
        try:
            import re
            # Find the binary string
            bin_match = re.search(r'([01]{5,})', task)
            if bin_match:
                s = bin_match.group(1)
                code = f'''
s = "{s}"
n = len(s)
zeros = s.count('0')
ones = s.count('1')
if abs(zeros - ones) > 1:
    print(-1)
else:
    def cost(pattern):
        c = 0
        for i in range(n):
            if s[i] != pattern[i]:
                c += 1
        return c // 2
    # pattern starts with 0
    p0 = ''.join('0' if i%2==0 else '1' for i in range(n))
    # pattern starts with 1
    p1 = ''.join('1' if i%2==0 else '0' for i in range(n))
    best = float('inf')
    if zeros == (n+1)//2 or zeros == n//2:
        best = min(best, cost(p0))
    if ones == (n+1)//2 or ones == n//2:
        best = min(best, cost(p1))
    print(best)
'''
                result = env.python(code)
                if result["stdout"]:
                    return result["stdout"].strip()
        except Exception:
            pass

    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Try deterministic python solution first
    py_answer = try_python_solve(task, env)
    if py_answer is not None:
        return py_answer

    # Fall back to small model with better prompting
    prompt = task + "\n\nThink step by step, then give ONLY the final answer on the last line with no extra text."
    return env.small(prompt, max_tokens=350)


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
        + "\n\nYOUR CURRENT FILE:\n"
        + source
        + "\n\nYOUR SCORE: "
        + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one "
        + FENCE
        + "python code block."
    )
    return extract(env.big(prompt))
