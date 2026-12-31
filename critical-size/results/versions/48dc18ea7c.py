
"""Version 1: improved solve() with task-specific strategies and Python execution."""

import re
import math
import json
from collections import defaultdict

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


def _extract_answer(text):
    """Try to extract a clean answer from model output."""
    if not text:
        return ""
    text = text.strip()
    # Remove common prefixes
    for prefix in ["The answer is", "Answer:", "Answer is", "I think", "I believe", "It is", "It's"]:
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].strip()
    # Remove trailing period
    if text.endswith('.'):
        text = text[:-1].strip()
    return text


def _count_legs(task, env):
    """Solve leg-counting problems."""
    animal_legs = {
        'flatworm': 0, 'jellyfish': 0, 'butterfly': 6, 'dog': 4, 'duck': 2,
        'cricket': 6, 'tiger': 4, 'cat': 4, 'sheep': 4, 'cockroach': 6,
        'ant': 6, 'spider': 8, 'snake': 0, 'eagle': 2, 'horse': 4,
        'cow': 4, 'pig': 4, 'rabbit': 4, 'chicken': 2, 'fish': 0,
        'shark': 0, 'whale': 0, 'dolphin': 0, 'bat': 4, 'mouse': 4,
        'rat': 4, 'goat': 4, 'lamb': 4, 'ox': 4, 'bull': 4,
        'bear': 4, 'lion': 4, 'elephant': 4, 'giraffe': 4,
        'zebra': 4, 'monkey': 4, 'gorilla': 4, 'chimpanzee': 4,
        'penguin': 2, 'parrot': 2, 'canary': 2, 'robin': 2,
        'sparrow': 2, 'eagle': 2, 'falcon': 2, 'hawk': 2,
        'owl': 2, 'dove': 2, 'pigeon': 2, 'swan': 2,
        'goose': 2, 'turkey': 2, 'peacock': 2, 'flamingo': 2,
        'insect': 6, 'centipede': 100, 'millipede': 100,
        'worm': 0, 'snail': 0, 'slug': 0, 'octopus': 8,
        'squid': 8, 'starfish': 5, 'crab': 8, 'lobster': 8,
        'shrimp': 6, 'prawn': 6, 'scorpion': 8,
    }
    
    # Parse the task to find animal counts
    # Pattern: "X animal" or "X animals" or "X animal_s"
    total = 0
    # Find all "number animal" patterns
    pattern = r'(\d+)\s+([a-zA-Z]+)'
    matches = re.findall(pattern, task)
    for count_str, animal in matches:
        count = int(count_str)
        animal_key = animal.lower().rstrip('s').rstrip('e')
        # Try exact match, then without trailing s
        legs = animal_legs.get(animal_key, None)
        if legs is None:
            legs = animal_legs.get(animal.lower(), None)
        if legs is None:
            # Try removing trailing 's'
            if animal.lower().endswith('s'):
                legs = animal_legs.get(animal.lower()[:-1], None)
        if legs is not None:
            total += count * legs
    
    # If we found animals, return the total
    if matches:
        return str(total)
    return None


def _reverse_words(task, env):
    """Solve word-reversal problems."""
    # Find the list of words to reverse
    # Look for patterns like "Reverse this list of words: word1, word2, word3"
    # or "Reverse the following words: ..."
    
    # Extract the words after a colon or similar separator
    # Try to find the part after "words:" or "list of words:"
    match = re.search(r'(?:words|list)\s*:\s*(.+)', task, re.IGNORECASE)
    if match:
        words_str = match.group(1).strip()
        # Split by comma
        words = [w.strip() for w in words_str.split(',')]
        words.reverse()
        return ', '.join(words)
    
    # Try another pattern
    match = re.search(r'reverse\s+(?:this\s+)?(?:list\s+of\s+)?(?:the\s+)?(?:following\s+)?(?:words|list)\s*:\s*(.+)', task, re.IGNORECASE)
    if match:
        words_str = match.group(1).strip()
        words = [w.strip() for w in words_str.split(',')]
        words.reverse()
        return ', '.join(words)
    
    return None


def _binary_swaps(task, env):
    """Solve binary string alternating swaps problem."""
    # Extract the binary string
    match = re.search(r'[\d]+\s*:\s*([01]+)', task)
    if not match:
        match = re.search(r'([01]{4,})', task)
    if not match:
        return None
    
    s = match.group(1)
    n = len(s)
    
    # Count zeros and ones
    zeros = s.count('0')
    ones = s.count('1')
    
    # For alternating, we need |zeros - ones| <= 1
    if abs(zeros - ones) > 1:
        return "-1"
    
    # Try both patterns: starting with 0 or starting with 1
    def min_swaps_for_pattern(pattern):
        """Count mismatches and compute min swaps."""
        mismatches_0_to_1 = 0  # positions where s has 0 but pattern has 1
        mismatches_1_to_0 = 0  # positions where s has 1 but pattern has 0
        for i in range(n):
            expected = pattern[i % 2]
            if s[i] != expected:
                if s[i] == '0':
                    mismatches_0_to_1 += 1
                else:
                    mismatches_1_to_0 += 1
        # Each swap fixes one 0->1 and one 1->0 mismatch
        # Min swaps = max(mismatches_0_to_1, mismatches_1_to_0)
        # Actually, they should be equal if the pattern is valid
        return max(mismatches_0_to_1, mismatches_1_to_0)
    
    # Pattern starting with 0: 0101...
    pattern0 = '01' * (n // 2) + ('0' if n % 2 else '')
    # Pattern starting with 1: 1010...
    pattern1 = '10' * (n // 2) + ('1' if n % 2 else '')
    
    result0 = min_swaps_for_pattern(pattern0)
    result1 = min_swaps_for_pattern(pattern1)
    
    return str(min(result0, result1))


def _family_relations(task, env):
    """Solve family relation problems."""
    # This is complex - use the small model with a better prompt
    prompt = task + """

Here are common family relations:
- Father: male parent
- Mother: female parent
- Son: male child
- Daughter: female child
- Brother: male sibling
- Sister: female sibling
- Grandfather: father's or mother's father
- Grandmother: father's or mother's mother
- Uncle: parent's brother
- Aunt: parent's sister
- Nephew: sibling's son
- Niece: sibling's daughter
- Husband: married male
- Wife: married female
- Father-in-law: spouse's father
- Mother-in-law: spouse's mother
- Son-in-law: spouse's son
- Daughter-in-law: spouse's daughter
- Brother-in-law: spouse's brother or sister's husband
- Sister-in-law: spouse's sister or brother's wife

Analyze the family relationships step by step, then give the single-word answer."""
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    return _extract_answer(reply)


def _solve_with_python(task, env):
    """Try to solve using Python code generated by the small model."""
    prompt = task + """

Write a short Python program that computes the answer. Print only the final answer, no explanation. Use print() to output the answer."""
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract code
    code = reply
    # Try to find code block
    if "```python" in reply:
        code = reply.split("```python")[1].split("```")[0]
    elif "```" in reply:
        code = reply.split("```")[1]
    
    # Clean up - remove any non-code text
    lines = []
    in_code = False
    for line in code.split('\n'):
        line_stripped = line.strip()
        if line_stripped.startswith('import ') or line_stripped.startswith('from '):
            lines.append(line)
            in_code = True
        elif in_code or line_stripped.startswith('def ') or line_stripped.startswith('print') or \
             line_stripped.startswith('x') or line_stripped.startswith('y') or \
             line_stripped.startswith('z') or line_stripped.startswith('total') or \
             line_stripped.startswith('result') or line_stripped.startswith('answer') or \
             line_stripped.startswith('n') or line_stripped.startswith('s') or \
             line_stripped.startswith('count') or line_stripped.startswith('sum'):
            lines.append(line)
    
    code = '\n'.join(lines)
    
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return stdout
    except:
        pass
    
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Try specific strategies first
    task_lower = task.lower()
    
    # Leg counting
    if 'legs' in task_lower and ('how many' in task_lower or 'total' in task_lower):
        result = _count_legs(task, env)
        if result is not None:
            return result
    
    # Word reversal
    if 'reverse' in task_lower and ('words' in task_lower or 'list' in task_lower):
        result = _reverse_words(task, env)
        if result is not None:
            return result
    
    # Binary swaps
    if 'binary' in task_lower and 'alternating' in task_lower:
        result = _binary_swaps(task, env)
        if result is not None:
            return result
    
    # Family relations
    if any(word in task_lower for word in ['father', 'mother', 'son', 'daughter', 'brother', 'sister', 'married', 'child', 'relation']):
        result = _family_relations(task, env)
        if result:
            return result
    
    # Try Python-based solution for mathematical problems
    if any(word in task_lower for word in ['calculate', 'compute', 'what is', 'how many', 'find', 'determine', 'solve']):
        result = _solve_with_python(task, env)
        if result:
            return result
    
    # Fallback: use small model with direct answer request
    reply = env.small(task + "\n\nReply with only the final answer, no explanation.", temperature=0.0, max_tokens=350)
    return _extract_answer(reply)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Focus on making solve() more robust: try multiple strategies, use Python execution for math, and handle edge cases.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
