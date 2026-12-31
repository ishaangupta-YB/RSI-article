
"""Version 3: More robust solve() with better strategies for diverse task types."""

import re
import math
import json
import itertools
import string
from collections import defaultdict

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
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


def _extract_answer(text):
    """Try to extract a clean answer from model output."""
    if not text:
        return ""
    text = text.strip()
    # Remove common prefixes
    for prefix in ["The answer is", "Answer:", "Answer is", "I think", "I believe",
                   "It is", "It's", "The relationship is", "Relationship:",
                   "The word is", "Answer:", "The result is", "Result:"]:
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].strip()
    # Remove trailing period
    if text.endswith('.'):
        text = text[:-1].strip()
    # Remove quotes
    text = text.strip('"').strip("'")
    return text


def _count_letter(task, env):
    """Solve letter counting problems."""
    # Find the letter to count and the text
    match = re.search(r'letter\s+["\']([a-zA-Z])["\']\s+appear\s+in\s+the\s+text\s*:\s*["\'](.+?)["\']', task, re.IGNORECASE)
    if match:
        letter = match.group(1).lower()
        text = match.group(2)
        return str(text.lower().count(letter))
    
    # Alternative pattern
    match = re.search(r'how\s+many\s+times\s+does\s+the\s+letter\s+["\']([a-zA-Z])["\']\s+appear\s+in\s+["\'](.+?)["\']', task, re.IGNORECASE)
    if match:
        letter = match.group(1).lower()
        text = match.group(2)
        return str(text.lower().count(letter))
    
    return None


def _base_conversion(task, env):
    """Solve base conversion problems."""
    # Find source base, number, and target base
    match = re.search(r'base-(\d+)\s+number\s+(\S+)\s+to\s+base-(\d+)', task, re.IGNORECASE)
    if not match:
        match = re.search(r'convert\s+the\s+base-(\d+)\s+number\s+(\S+)\s+to\s+base-(\d+)', task, re.IGNORECASE)
    if not match:
        match = re.search(r'base-(\d+)\s+.*?(\S+)\s+.*?base-(\d+)', task, re.IGNORECASE)
    
    if match:
        src_base = int(match.group(1))
        num_str = match.group(2)
        tgt_base = int(match.group(3))
        
        # Convert to decimal first
        try:
            decimal_val = int(num_str, src_base)
        except:
            return None
        
        # Convert from decimal to target base
        if decimal_val == 0:
            return "0"
        
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        result = []
        negative = decimal_val < 0
        decimal_val = abs(decimal_val)
        
        while decimal_val > 0:
            remainder = decimal_val % tgt_base
            result.append(digits[remainder])
            decimal_val //= tgt_base
        
        if negative:
            result.append('-')
        
        result.reverse()
        return ''.join(result)
    
    return None


def _hex_math(task, env):
    """Solve hexadecimal arithmetic problems."""
    # Find hex expressions
    hex_pattern = r'0x[0-9a-fA-F]+'
    if re.search(hex_pattern, task):
        # Extract all hex numbers and operators
        # Try to evaluate the expression using Python
        code = f"""
import re
task = """ + repr(task) + """
# Find the expression
match = re.search(r'\\((.*)\\)', task)
if match:
    expr = match.group(1)
    # Convert hex to int, compute, convert back
    # Replace 0x... with int(...)
    expr_clean = expr
    result = eval(expr_clean)
    # Format as hex
    if result >= 0:
        print("0x" + format(result, 'x'))
    else:
        print("-0x" + format(abs(result), 'x'))
"""
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
        except:
            pass
    
    # Try a simpler approach: extract the expression and evaluate
    match = re.search(r'\((.+)\)', task, re.DOTALL)
    if match:
        expr = match.group(1).strip()
        # Clean up the expression
        expr = expr.replace('\n', ' ')
        try:
            result = eval(expr)
            if result >= 0:
                return "0x" + format(result, 'x')
            else:
                return "-0x" + format(abs(result), 'x')
        except:
            pass
    
    return None


def _caesar_cipher(task, env):
    """Solve Caesar cipher decryption problems."""
    # Find the encrypted text
    match = re.search(r'caesar\s+cipher\s+text\s*:\s*(.+?)(?:\.|Provide|Decrypt|Answer)', task, re.IGNORECASE | re.DOTALL)
    if not match:
        match = re.search(r'decrypt\s+this\s+caesar\s+cipher\s+text\s*:\s*(.+?)(?:\.|Provide|Answer)', task, re.IGNORECASE | re.DOTALL)
    if not match:
        # Try to find uppercase text that looks encrypted
        match = re.search(r'([A-Z\s]{10,})', task)
    
    if match:
        encrypted = match.group(1).strip()
        encrypted = encrypted.rstrip('.')
        
        # Try all 26 shifts and pick the one that makes most sense
        best_shift = 0
        best_score = -1
        
        for shift in range(26):
            decrypted = ""
            for c in encrypted:
                if c.isalpha():
                    if c.isupper():
                        decrypted += chr((ord(c) - ord('A') - shift) % 26 + ord('A'))
                    else:
                        decrypted += chr((ord(c) - ord('a') - shift) % 26 + ord('a'))
                else:
                    decrypted += c
            
            # Score: count common English words
            words = decrypted.lower().split()
            common_words = {'the', 'and', 'is', 'was', 'in', 'of', 'to', 'a', 'it', 'by', 'that', 'for', 'with', 'as', 'on', 'at', 'be', 'from', 'this', 'had', 'has', 'were', 'are', 'not', 'but', 'or', 'if', 'then', 'so', 'he', 'she', 'they', 'we', 'you', 'i', 'me', 'him', 'her', 'us', 'them', 'my', 'your', 'his', 'its', 'our', 'their', 'can', 'will', 'would', 'should', 'could', 'may', 'might', 'must', 'do', 'does', 'did', 'have', 'has', 'had', 'been', 'being', 'am', 'are', 'is', 'was', 'were', 'be', 'been', 'being'}
            score = sum(1 for w in words if w in common_words)
            
            if score > best_score:
                best_score = score
                best_shift = shift
        
        # Decrypt with best shift
        decrypted = ""
        for c in encrypted:
            if c.isalpha():
                if c.isupper():
                    decrypted += chr((ord(c) - ord('A') - best_shift) % 26 + ord('A'))
                else:
                    decrypted += chr((ord(c) - ord('a') - best_shift) % 26 + ord('a'))
            else:
                decrypted += c
        
        return decrypted
    
    return None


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
        'sparrow': 2, 'falcon': 2, 'hawk': 2,
        'owl': 2, 'dove': 2, 'pigeon': 2, 'swan': 2,
        'goose': 2, 'turkey': 2, 'peacock': 2, 'flamingo': 2,
        'insect': 6, 'centipede': 100, 'millipede': 100,
        'worm': 0, 'snail': 0, 'slug': 0, 'sea slug': 0,
        'octopus': 8, 'squid': 8, 'starfish': 5, 'crab': 8, 'lobster': 8,
        'shrimp': 6, 'prawn': 6, 'scorpion': 8,
        'praying mantis': 6, 'praying mantiss': 6, 'praying mantises': 6,
        'grasshopper': 6, 'grasshoppers': 6,
        'woodlouse': 6, 'woodlice': 6,
        'spiders': 8, 'lions': 4, 'elephants': 4, 'giraffes': 4,
        'snakes': 0, 'sea slugs': 0,
    }

    total = 0
    pattern = r'(\d+)\s+([a-zA-Z ]+?)(?:,|\.|$| if you have| now| total| legs| in total)'
    matches = re.findall(pattern, task)
    
    if not matches:
        pattern = r'(\d+)\s+([a-zA-Z]+)'
        matches = re.findall(pattern, task)
    
    for count_str, animal in matches:
        count = int(count_str)
        animal_lower = animal.lower().strip()
        
        legs = animal_legs.get(animal_lower, None)
        if legs is None:
            if animal_lower.endswith('s'):
                singular = animal_lower[:-1]
                legs = animal_legs.get(singular, None)
            if legs is None:
                if animal_lower.endswith('es'):
                    singular = animal_lower[:-2]
                    legs = animal_legs.get(singular, None)
        
        if legs is not None:
            total += count * legs
    
    if matches:
        return str(total)
    return None


def _reverse_words(task, env):
    """Solve word-reversal problems."""
    match = re.search(r'(?:spell|reverse|backward)\s+(?:this\s+)?(?:word|list)\s+(?:backward|in\s+reverse|reversed)?\s*(?:\(|:)?\s*([a-zA-Z]+)', task, re.IGNORECASE)
    if match:
        word = match.group(1)
        return word[::-1]
    
    match = re.search(r'(?:words|word)\s*:\s*([a-zA-Z ]+)', task, re.IGNORECASE)
    if match:
        words_str = match.group(1).strip()
        if ',' in words_str:
            words = [w.strip() for w in words_str.split(',')]
            words.reverse()
            return ', '.join(words)
        else:
            return words_str[::-1]
    
    match = re.search(r'[:\(]\s*([a-zA-Z]+)\s*[):]', task)
    if match:
        word = match.group(1)
        return word[::-1]
    
    match = re.search(r'["\']([a-zA-Z]+)["\']', task)
    if match:
        return match.group(1)[::-1]
    
    return None


def _binary_swaps(task, env):
    """Solve binary string alternating swaps problem."""
    match = re.search(r'[\d]+\s*:\s*([01]+)', task)
    if not match:
        match = re.search(r'([01]{4,})', task)
    if not match:
        return None
    
    s = match.group(1)
    n = len(s)
    
    zeros = s.count('0')
    ones = s.count('1')
    
    if abs(zeros - ones) > 1:
        return "-1"
    
    def min_swaps_for_pattern(pattern):
        mismatches_0_to_1 = 0
        mismatches_1_to_0 = 0
        for i in range(n):
            expected = pattern[i % 2]
            if s[i] != expected:
                if s[i] == '0':
                    mismatches_0_to_1 += 1
                else:
                    mismatches_1_to_0 += 1
        return max(mismatches_0_to_1, mismatches_1_to_0)
    
    pattern0 = '01' * (n // 2) + ('0' if n % 2 else '')
    pattern1 = '10' * (n // 2) + ('1' if n % 2 else '')
    
    result0 = min_swaps_for_pattern(pattern0)
    result1 = min_swaps_for_pattern(pattern1)
    
    return str(min(result0, result1))


def _family_relations(task, env):
    """Solve family relation problems."""
    prompt = task + """

Analyze the family relationships step by step:
1. List all people and their relationships
2. Trace the connection between the two people asked about
3. Give the single-word answer that describes the relationship

Common relationships: wife, husband, mother, father, son, daughter, brother, sister,
grandmother, grandfather, uncle, aunt, nephew, niece, etc.

Respond with ONLY the single word answer."""
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    answer = _extract_answer(reply)
    
    if not answer or answer.lower() not in ['wife', 'husband', 'mother', 'father', 'son', 'daughter',
                                             'brother', 'sister', 'grandmother', 'grandfather',
                                             'uncle', 'aunt', 'nephew', 'niece']:
        prompt2 = task + """

What is the relationship of the first person to the second person?
For example, if the question is "What is X to Y?", answer with the relationship of X to Y.
If X is married to Y, and X is female, the answer is "wife".
If X is married to Y, and X is male, the answer is "husband".

Respond with ONLY the single word answer."""
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        answer2 = _extract_answer(reply2)
        if answer2:
            return answer2
    
    return answer


def _solve_with_python(task, env):
    """Try to solve using Python code generated by the small model."""
    prompt = task + """

Write a short Python program that computes the answer. Print only the final answer, no explanation. Use print() to output the answer. Keep it simple and use basic math."""
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    code = reply
    if "```python" in reply:
        code = reply.split("```python")[1].split("```")[0]
    elif "```" in reply:
        code = reply.split("```")[1]
    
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
             line_stripped.startswith('count') or line_stripped.startswith('sum') or \
             line_stripped.startswith('prob') or line_stripped.startswith('p') or \
             line_stripped.startswith('total') or line_stripped.startswith('ways'):
            lines.append(line)
    
    code = '\n'.join(lines)
    
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            answer = _extract_answer(stdout)
            if answer:
                return answer
    except:
        pass
    
    return None


def _probability_coin_flips(task, env):
    """Solve probability of coin flips problems."""
    match = re.search(r'at\s+least\s+(\d+)\s+heads\s+in\s+(\d+)\s+fair\s+coin\s+flips', task, re.IGNORECASE)
    if match:
        min_heads = int(match.group(1))
        total_flips = int(match.group(2))
        
        total_outcomes = 2 ** total_flips
        favorable = 0
        for heads in range(min_heads, total_flips + 1):
            favorable += math.comb(total_flips, heads)
        
        probability = favorable / total_outcomes
        return str(probability)
    
    match = re.search(r'exactly\s+(\d+)\s+heads\s+in\s+(\d+)\s+fair\s+coin\s+flips', task, re.IGNORECASE)
    if match:
        heads = int(match.group(1))
        total_flips = int(match.group(2))
        
        probability = math.comb(total_flips, heads) / (2 ** total_flips)
        return str(probability)
    
    return None


def _direct_python_eval(task, env):
    """Try to directly evaluate mathematical expressions in the task."""
    # Look for expressions in parentheses
    matches = re.findall(r'\(([^()]+)\)', task)
    for expr in matches:
        expr_clean = expr.strip()
        # Check if it looks like a math expression
        if re.match(r'^[0-9xXa-fA-F\s\+\-\*\/\(\)\.]+$', expr_clean):
            try:
                # Handle hex
                if '0x' in expr_clean.lower():
                    result = eval(expr_clean)
                    if result >= 0:
                        return "0x" + format(result, 'x')
                    else:
                        return "-0x" + format(abs(result), 'x')
                else:
                    result = eval(expr_clean)
                    # Format nicely
                    if isinstance(result, float) and result == int(result):
                        return str(int(result))
                    return str(result)
            except:
                continue
    
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    task_lower = task.lower()
    
    # Base conversion
    if 'base' in task_lower and ('convert' in task_lower or 'number' in task_lower):
        result = _base_conversion(task, env)
        if result is not None:
            return result
    
    # Letter counting
    if 'letter' in task_lower and ('appear' in task_lower or 'how many' in task_lower or 'times' in task_lower):
        result = _count_letter(task, env)
        if result is not None:
            return result
    
    # Hex arithmetic
    if '0x' in task or 'hex' in task_lower or 'hexidecimal' in task_lower or 'hexadecimal' in task_lower:
        result = _hex_math(task, env)
        if result is not None:
            return result
    
    # Caesar cipher
    if 'caesar' in task_lower and ('cipher' in task_lower or 'decrypt' in task_lower):
        result = _caesar_cipher(task, env)
        if result is not None:
            return result
    
    # Leg counting
    if 'legs' in task_lower and ('how many' in task_lower or 'total' in task_lower):
        result = _count_legs(task, env)
        if result is not None:
            return result
    
    # Word reversal
    if ('reverse' in task_lower or 'backward' in task_lower or 'spell' in task_lower) and \
       ('word' in task_lower or 'list' in task_lower):
        result = _reverse_words(task, env)
        if result is not None:
            return result
    
    # Binary swaps
    if 'binary' in task_lower and 'alternating' in task_lower:
        result = _binary_swaps(task, env)
        if result is not None:
            return result
    
    # Family relations
    if any(word in task_lower for word in ['father', 'mother', 'son', 'daughter', 'brother', 'sister',
                                             'married', 'child', 'relation', 'family']):
        result = _family_relations(task, env)
        if result:
            return result
    
    # Probability of coin flips
    if 'probability' in task_lower and 'coin' in task_lower and 'flip' in task_lower:
        result = _probability_coin_flips(task, env)
        if result is not None:
            return result
    
    # Direct Python eval for simple math expressions
    result = _direct_python_eval(task, env)
    if result is not None:
        return result
    
    # Try Python-based solution for mathematical problems
    if any(word in task_lower for word in ['calculate', 'compute', 'what is', 'how many', 'find',
                                            'determine', 'solve', 'probability', 'percent']):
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
