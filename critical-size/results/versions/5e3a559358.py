
"""Version 2: Use env.python() for all deterministic/math tasks. Extract expressions and compute."""

import re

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


def _try_python_math(task):
    """Try to detect a math/computation task and solve it with env.python()."""
    task_lower = task.lower()

    # Bit count: "how many 1 bits" / "popcount" / "number of 1s"
    if ("1 bit" in task_lower or "popcount" in task_lower or "number of 1s" in task_lower
            or "set bits" in task_lower or "how many bits" in task_lower):
        m = re.search(r'(\d+)', task)
        if m:
            n = int(m.group(1))
            r = env.python(f"print(bin({n}).count('1'))")
            out = r.get("stdout", "").strip()
            if out:
                return out

    # Hex arithmetic: contains 0x expressions with operators
    if "0x" in task.lower() and any(op in task for op in ['+', '-', '*', '>>', '<<', '&', '|', '^']):
        # Extract the expression in parentheses
        m = re.search(r'\((.+)\)', task, re.DOTALL)
        expr = m.group(1) if m else task
        # Clean up
        expr = expr.strip()
        code = f"try:\n  print(hex(eval('''{expr}''')))\nexcept:\n  print('ERR')\n"
        r = env.python(code)
        out = r.get("stdout", "").strip()
        if out and out != "ERR":
            return out

    # Dice probability: "1d20" style
    if re.search(r'\d+d\d+', task) and ("odds" in task_lower or "probability" in task_lower):
        # Extract dice and threshold
        dice = re.findall(r'(\d+)d(\d+)', task)
        # Find threshold: "rolling X or higher" / "sum of X" / "at least X"
        threshold_m = re.search(r'(?:rolling|sum|total|at least|or higher|or more)\s+(\d+)', task_lower)
        if not threshold_m:
            threshold_m = re.search(r'(\d+)\s*(?:or higher|or more|or above)', task_lower)
        if dice and threshold_m:
            threshold = int(threshold_m.group(1))
            # Build Python code to enumerate all outcomes
            dice_str = str(dice)
            code = f"""
import itertools
dice = {dice_str}
threshold = {threshold}
total = 1
for _, sides in dice:
    total *= sides
favorable = 0
for rolls in itertools.product(*[range(1, s+1) for _, s in dice]):
    if sum(rolls) >= threshold:
        favorable += 1
from math import gcd
g = gcd(favorable, total)
print(f"{favorable//g}/{total//g}")
"""
            r = env.python(code)
            out = r.get("stdout", "").strip()
            if out:
                return out

    # Animal legs / counting with a list of items and quantities
    if "legs" in task_lower or "how many" in task_lower:
        # Look for pattern: "N animal" pairs
        # Build a mapping of common animals to legs
        animal_legs = {
            'scorpion': 8, 'sheep': 4, 'shrimp': 10, 'woodlouse': 7,
            'praying mantis': 6, 'firefly': 6, 'lobster': 10, 'insect': 6,
            'bee': 6, 'spider': 8, 'ant': 6, 'fly': 6, 'beetle': 6,
            'crab': 10, 'centipede': 100, 'millipede': 200, 'snail': 0,
            'slug': 0, 'worm': 0, 'starfish': 5, 'jellyfish': 0,
            'octopus': 8, 'squid': 10, 'horse': 4, 'dog': 4, 'cat': 4,
            'cow': 4, 'pig': 4, 'sheep': 4, 'goat': 4, 'chicken': 2,
            'duck': 2, 'goose': 2, 'turkey': 2, 'eagle': 2, 'hawk': 2,
            'owl': 2, 'pigeon': 2, 'sparrow': 2, 'finch': 2, 'robin': 2,
            'canary': 2, 'parrot': 2, 'penguin': 2, 'seagull': 2,
            'lizard': 4, 'snake': 0, 'turtle': 4, 'frog': 4, 'toad': 4,
            'salamander': 4, 'newt': 4, 'crocodile': 4, 'alligator': 4,
            'elephant': 4, 'lion': 4, 'tiger': 4, 'bear': 4, 'wolf': 4,
            'fox': 4, 'deer': 4, 'rabbit': 4, 'squirrel': 4, 'mouse': 4,
            'rat': 4, 'hamster': 4, 'guinea pig': 4, 'chinchilla': 4,
            'ferret': 4, 'raccoon': 4, 'badger': 4, 'otter': 4,
            'seal': 0, 'whale': 0, 'dolphin': 0, 'shark': 0,
            'fish': 0, 'clownfish': 0, 'goldfish': 0, 'salmon': 0,
        }
        # Extract "N animal" patterns
        # Handle plural/singular
        total_legs = 0
        found_any = False
        # Find all "number + word" pairs
        for m in re.finditer(r'(\d+)\s+([a-zA-Z]+)', task):
            count = int(m.group(1))
            animal = m.group(2).lower().rstrip('s')  # crude depluralize
            # Try to match
            matched = False
            for aname, legs in animal_legs.items():
                if animal in aname or aname in animal:
                    total_legs += count * legs
                    matched = True
                    found_any = True
                    break
        if found_any:
            return str(total_legs)

    # Simple arithmetic: detect a pure math expression
    # Look for lines with only numbers and operators
    for line in task.split('\n'):
        line = line.strip()
        if re.match(r'^[\d\s+\-*/().,%^]+$', line) and any(c.isdigit() for c in line):
            # Try to eval
            try:
                val = eval(line.replace('^', '**'))
                if isinstance(val, float) and val == int(val):
                    return str(int(val))
                return str(val)
            except:
                pass

    # Number sequence / next number
    if "next number" in task_lower or "what comes next" in task_lower or "sequence" in task_lower:
        nums = re.findall(r'-?\d+', task)
        if len(nums) >= 3:
            nums = [int(n) for n in nums]
            code = f"""
nums = {nums}
# Try common patterns
diffs = [nums[i+1]-nums[i] for i in range(len(nums)-1)]
if len(set(diffs)) == 1:
    print(nums[-1] + diffs[0])
else:
    ratios = [nums[i+1]/nums[i] for i in range(len(nums)-1) if nums[i]!=0]
    if len(set(ratios)) == 1:
        print(nums[-1] * ratios[0])
    else:
        # second differences
        d2 = [diffs[i+1]-diffs[i] for i in range(len(diffs)-1)]
        if len(set(d2)) == 1:
            print(nums[-1] + diffs[-1] + d2[0])
        else:
            print(nums[-1] + diffs[-1])
"""
            r = env.python(code)
            out = r.get("stdout", "").strip()
            if out:
                try:
                    val = float(out)
                    if val == int(val):
                        return str(int(val))
                    return out
                except:
                    return out

    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()

    # First: try deterministic Python-based approaches
    result = _try_python_math(task)
    if result is not None:
        return result

    # Spell backward
    if "spell" in task_lower and "backward" in task_lower:
        import re
        match = re.search(r'([a-zA-Z]+)\s*$', task.strip())
        if match:
            return match.group(1)[::-1]
        for line in task.strip().split('\n'):
            if '->' in line:
                parts = line.split()
                if parts:
                    return parts[-1].strip()[::-1]

    # Caesar cipher
    if "caesar" in task_lower or "decrypt" in task_lower or "cipher" in task_lower:
        lines = task.strip().split('\n')
        cipher_text = ""
        for line in lines:
            alpha_chars = [c for c in line if c.isalpha()]
            if alpha_chars and sum(1 for c in alpha_chars if c.isupper()) > len(alpha_chars) * 0.5:
                cipher_text = line
                break
        if not cipher_text:
            for line in reversed(lines):
                alpha_chars = [c for c in line if c.isalpha()]
                if alpha_chars and sum(1 for c in alpha_chars if c.isupper()) > len(alpha_chars) * 0.5:
                    cipher_text = line
                    break
        if cipher_text:
            code = f"""
cipher = {repr(cipher_text)}
words_set = {{'the','and','for','of','to','in','a','is','was','are','be','that','it','with','or','not','on','as','by','at','from','this','which','their','they','had','has','have','his','her','him','he','she','we','you','our','out','but','all','can','will','would','should','could','may','might','must','shall','do','does','did','done','doing','been','being','am','were','than','then','so','if','when','where','how','what','who','whom','whose','why','such','each','every','no','nor','neither','either','both','few','more','most','other','some','any','only','own','same','too','very','just','now','here','there','up','down','over','under','again','further','after','before','between','into','through','during','above','below','into','onto','upon','about','against','among','across','around','along','beside','beyond','behind','front','near','opposite','toward','towards','away','back','forward','ahead','once','else','within','without','across','around','along'}}
best_shift = 0
best_score = -1
for shift in range(26):
    dec = ''
    for c in cipher:
        if c.isalpha():
            base = ord('A') if c.isupper() else ord('a')
            dec += chr((ord(c) - base - shift) % 26 + base)
        else:
            dec += c
    score = sum(1 for w in dec.lower().split() if w in words_set)
    if score > best_score:
        best_score = score
        best_shift = shift
for c in cipher:
    if c.isalpha():
        base = ord('A') if c.isupper() else ord('a')
        print(chr((ord(c) - base - best_shift) % 26 + base), end='')
    else:
        print(c, end='')
"""
            r = env.python(code)
            out = r.get("stdout", "").strip()
            if out:
                return out

    # Binary string alternating swaps
    if "binary string" in task_lower and "swap" in task_lower:
        m = re.search(r'([01]+)', task)
        if m:
            s = m.group(1)
            code = f"""
s = {repr(s)}
def min_swaps(s, target):
    even_m = sum(1 for i,(c,t) in enumerate(zip(s,target)) if c!=t and i%2==0)
    odd_m = sum(1 for i,(c,t) in enumerate(zip(s,target)) if c!=t and i%2==1)
    if even_m != odd_m:
        return float('inf')
    return even_m
n = len(s)
t1 = ''.join('01'[i%2] for i in range(n))
t2 = ''.join('10'[i%2] for i in range(n))
ans = min(min_swaps(s,t1), min_swaps(s,t2))
print(int(ans) if ans != float('inf') else -1)
"""
            r = env.python(code)
            out = r.get("stdout", "").strip()
            if out:
                return out

    # Family relationship
    if "related to" in task_lower or "relationship" in task_lower or "family" in task_lower:
        prompt = task + "\n\nThink step by step. Trace the family relationships. Reply with ONLY the single word answer (e.g., 'daughter', 'uncle', 'cousin')."
        return env.small(prompt, temperature=0.0, max_tokens=50).strip()

    # General: use small model
    prompt = task + "\n\nReply with only the final answer, no explanation."
    return env.small(prompt, temperature=0.0, max_tokens=200).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey insights:\n"
        "1. The small model is unreliable for arithmetic, algorithms, and complex reasoning. Use env.python() for ANY task involving numbers, math, or deterministic computation.\n"
        "2. For math tasks: extract the numeric expression from the task text and eval it in Python.\n"
        "3. For combinatorics/probability: write Python code to enumerate or compute.\n"
        "4. For string manipulation: write Python code.\n"
        "5. Only use env.small() for tasks that genuinely require language understanding (riddles, wordplay, simple Q&A without math).\n"
        "6. Be aggressive about using env.python() - if there are numbers in the task, try to compute in Python first.\n"
        "7. Handle edge cases: negative numbers, fractions, hex, etc.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
