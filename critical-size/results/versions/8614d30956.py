
"""Version 2. Improved answer extraction, better computation, handle more task types."""

import re
import math
import json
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


def _run_python(env, code, stdin=""):
    """Run code, return stripped stdout or None on failure."""
    try:
        res = env.python(code, stdin)
        out = (res.get("stdout") or "").strip()
        err = (res.get("stderr") or "").strip()
        if out == "" and err:
            return None
        return out
    except Exception:
        return None


def _extract_answer(text):
    """Extract just the answer from text that might have explanations."""
    if not text:
        return ""
    text = text.strip()
    
    # If it's already a clean answer (number, short word, fraction), return it
    if re.match(r'^-?\d+$', text) or re.match(r'^\d+/\d+$', text) or re.match(r'^0x[0-9a-fA-F]+$', text):
        return text
    
    # Look for patterns like "answer is X", "answer: X", etc.
    patterns = [
        r'(?:answer|result|output)\s*(?:is|:|=)\s*([^\n]+)',
        r'([^\n]+?)(?:\s*is\s+the\s+answer)',
        r'^\s*([^\n]+?)\s*$',
    ]
    for pat in patterns:
        m = re.search(pat, text, re.I)
        if m:
            candidate = m.group(1).strip()
            # Clean up
            candidate = candidate.rstrip('.')
            if candidate:
                return candidate
    
    # Take last non-empty line
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return text


def _solve_direct_computation(task, env):
    """Handle simple computations directly without asking the small model."""
    t = task.strip()
    
    # Reverse a word: "Spell this word backward (example: sun -> nus): parastas"
    m = re.search(r'Spell this word backward.*?:\s*(\w+)\s*$', t, re.I)
    if m:
        return m.group(1)[::-1]
    
    # Bit counting: "How many 1 bits are there in the binary representation of the number 603303987?"
    m = re.search(r'How many 1 bits.*?number\s+(\d+)', t, re.I)
    if m:
        n = int(m.group(1))
        return str(bin(n).count('1'))
    
    # Hex to binary or similar
    m = re.search(r'binary representation of\s+(0x[0-9a-fA-F]+|\d+)', t, re.I)
    if m:
        val = m.group(1)
        if val.startswith('0x'):
            n = int(val, 16)
        else:
            n = int(val)
        return bin(n)
    
    return None


def _solve_legs(task, env):
    """Count animal legs."""
    # Extract animal counts
    # Pattern: "3 fireflys, 1 wasp, ..."
    animals_part = re.search(r'if you have\s+(.+?)\s*\?*$', task, re.I)
    if not animals_part:
        return None
    
    text = animals_part.group(1)
    
    # Parse "N animal" pairs
    pairs = re.findall(r'(\d+)\s+([a-z]+)', text, re.I)
    if not pairs:
        return None
    
    # Standard leg counts
    leg_map = {
        'spider': 8, 'arachnid': 8,
        'insect': 6, 'ant': 6, 'bee': 6, 'wasp': 6, 'fly': 6, 'mosquito': 6,
        'beetle': 6, 'cockroach': 6, 'grasshopper': 6, 'cricket': 6,
        'firefly': 6, 'fireflys': 6, 'dragonfly': 6, 'butterfly': 6,
        'cat': 4, 'dog': 4, 'horse': 4, 'cow': 4, 'pig': 4, 'sheep': 4,
        'elephant': 4, 'lion': 4, 'tiger': 4, 'bear': 4, 'deer': 4,
        'chicken': 2, 'bird': 2, 'rooster': 2, 'hen': 2,
        'human': 2, 'person': 2,
        'snake': 0, 'worm': 0, 'fish': 0,
        'crab': 10,  # 8 walking legs + 2 claws (some count 8)
        'centipede': 100,  # varies
        'millipede': 200,  # varies
    }
    
    total = 0
    for count_str, animal in pairs:
        count = int(count_str)
        animal_lower = animal.lower()
        # Try singular
        legs = leg_map.get(animal_lower)
        if legs is None:
            # Try removing trailing s
            legs = leg_map.get(animal_lower.rstrip('s'))
        if legs is None:
            # Default: insects 6, others unknown
            if animal_lower.endswith('fly') or animal_lower.endswith('s'):
                legs = 6
            else:
                legs = 4  # default for mammals
        total += count * legs
    
    return str(total)


def _solve_dice_probability(task, env):
    """Compute dice probability as fraction."""
    # Parse dice: "1d20, 1d15, 1d11, 1d9"
    dice_match = re.search(r'I have these dice:\s*([0-9d,\s]+)', task, re.I)
    if not dice_match:
        return None
    
    dice_text = dice_match.group(1)
    dice = []
    for part in dice_text.split(','):
        part = part.strip()
        m = re.match(r'(\d+)d(\d+)', part)
        if m:
            count = int(m.group(1))
            sides = int(m.group(2))
            for _ in range(count):
                dice.append(sides)
    
    # Find target: "rolling X or higher"
    target_match = re.search(r'rolling\s+(\d+)\s+or\s+higher', task, re.I)
    if not target_match:
        return None
    target = int(target_match.group(1))
    
    # Count favorable outcomes
    total = 0
    favorable = 0
    
    # Use itertools.product for small cases
    from itertools import product
    
    for roll in product(*[range(1, s+1) for s in dice]):
        total += 1
        if sum(roll) >= target:
            favorable += 1
    
    if total == 0:
        return None
    
    frac = Fraction(favorable, total)
    return str(frac)


def _looks_computational(task):
    """Heuristics: does this task likely have a computable answer?"""
    t = task.lower()
    
    # Word reversal
    if re.search(r'spell.*backward', t) or re.search(r'reverse.*word', t):
        return True
    
    # Bit counting
    if re.search(r'how many 1 bits', t) or re.search(r'count.*bits?', t):
        return True
    
    # Legs
    if re.search(r'legs.*total', t) or re.search(r'how many legs', t):
        return True
    
    # Dice probability
    if re.search(r'dice.*odds|odds.*dice|probability.*dice', t):
        return True
    
    # Binary string operations
    if re.search(r'binary string.*swap|minimum.*swap.*alternat', t):
        return True
    
    # Bit/hex operations
    if re.search(r'0x[0-9a-f]+', t) or re.search(r'\b(bit|binary|hex|hexadecimal|twos|two\'s|shift|>>|<<)\b', t):
        return True
    
    # Counting things
    if re.search(r'\bhow many\b', t) or re.search(r'\bcount\b', t):
        return True
    
    # Arithmetic
    if re.search(r'\b(sum|product|difference|average|mean|median|total|factor|prime|gcd|lcm|modulus|remainder|divisible)\b', t):
        return True
    
    # Probability with fractions
    if re.search(r'\bodds\b|\bprobability\b', t):
        return True
    
    return False


def _solve_computational(task, env):
    """Ask the small model to write a Python program that computes the answer."""
    prompt = (
        "Write a short Python program that computes the answer to the task below "
        "and prints ONLY the final answer (no extra text, no explanation).\n\n"
        "TASK:\n" + task + "\n\n"
        "Rules:\n"
        "- Use only the standard library.\n"
        "- Print the exact final answer and nothing else.\n"
        "- If the answer is a fraction like a/b, print it as a/b (use fractions.Fraction).\n"
        "- If it is a hex value, print it in the form 0x... as requested.\n"
        "- Do not print any explanatory text.\n\n"
        "Reply with the program in a ```python code block."
    )
    
    for _ in range(3):
        try:
            reply = env.small(prompt, max_tokens=400)
        except Exception:
            break
        
        # Extract code
        code = None
        if FENCE + "python" in reply:
            try:
                code = extract(reply)
            except Exception:
                code = None
        
        if code is None and "print" in reply:
            # Try to find code block
            m = re.search(r'```(?:python)?\s*\n(.*?)```', reply, re.S)
            if m:
                code = m.group(1)
            elif "print" in reply:
                code = reply
        
        if code is None:
            continue
        
        out = _run_python(env, code)
        if out:
            # Extract just the answer
            answer = _extract_answer(out)
            if answer:
                return answer
    
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # 1) Try direct computation for simple, well-defined tasks
    direct = _solve_direct_computation(task, env)
    if direct:
        return direct
    
    # 2) Try legs counting
    if re.search(r'legs.*total|how many legs', task, re.I):
        legs = _solve_legs(task, env)
        if legs:
            return legs
    
    # 3) Try dice probability
    if re.search(r'dice.*odds|odds.*dice|probability.*dice', task, re.I):
        prob = _solve_dice_probability(task, env)
        if prob:
            return prob
    
    # 4) If it looks computational, ask small model to write code
    if _looks_computational(task):
        ans = _solve_computational(task, env)
        if ans:
            return ans
    
    # 5) Family relationships / natural language reasoning
    if re.search(r'related to|relationship|how is .* related', task, re.I):
        prompt = (
            task.strip() +
            "\n\nBased on the family relationships described, what is the relationship? "
            "Reply with ONLY the relationship as one word (e.g., husband, wife, father, mother, son, daughter, brother, sister)."
        )
        try:
            reply = env.small(prompt, max_tokens=100, temperature=0.0)
            answer = _extract_answer(reply)
            if answer:
                # Clean up to one word
                answer = answer.split()[0].lower().strip('.,!?')
                return answer
        except Exception:
            pass
    
    # 6) Fallback: ask the small model directly
    prompt = (
        task.strip() +
        "\n\nThink step by step, then reply with ONLY the final answer "
        "on the last line, with no extra commentary after it. "
        "The answer should be as concise as possible."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        reply = ""
    
    if not reply:
        return ""
    
    answer = _extract_answer(reply)
    return answer


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] +
        "\nEXPECTED: " + r["expected"] +
        "\nGOT: " + str(r["got"]) +
        (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
