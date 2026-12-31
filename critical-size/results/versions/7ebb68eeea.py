
"""Version 2: Focus on having small model write Python code for computation, robust answer extraction."""

import re
import string
from math import gcd
from fractions import Fraction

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


def _extract_number(text):
    """Extract a clean numeric answer from text."""
    if not text:
        return ""
    text = text.strip()
    # Remove common prefixes
    text = re.sub(r'^(final answer|answer|result|output|the answer is|the result is)[:\s]*', '', text, flags=re.IGNORECASE)
    text = text.strip().rstrip('.').strip()
    # Try to find a number
    m = re.search(r'-?\d+\.?\d*', text)
    if m:
        return m.group(0)
    # Try to find a fraction
    m = re.search(r'-?\d+\s*/\s*-?\d+', text)
    if m:
        return m.group(0).replace(' ', '')
    return text


def _run_python_code(code, env):
    """Run Python code and return stdout."""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return stdout
    except:
        pass
    return ""


def _solve_with_code(task, env):
    """Ask small model to write Python code to solve the task, then execute it."""
    prompt = (
        task + "\n\n"
        "Write a short Python program that computes the answer. "
        "The program should print only the final answer (a number or short string), nothing else. "
        "Do not print any explanation. Just print the answer.\n"
        "Reply with only the Python code in a code block."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract code
    code_match = re.search(r'```(?:python)?\s*(.*?)```', reply, re.DOTALL)
    if code_match:
        code = code_match.group(1).strip()
        result = _run_python_code(code, env)
        if result:
            return result
    
    # Fallback: try to extract answer from reply
    return _extract_number(reply)


def _try_caesar(text):
    """Try all Caesar shifts and return the most likely plaintext."""
    best = None
    best_score = -1
    for shift in range(1, 26):
        candidate = []
        for c in text:
            if c.isalpha():
                base = ord('A') if c.isupper() else ord('a')
                candidate.append(chr((ord(c) - base - shift) % 26 + base))
            else:
                candidate.append(c)
        candidate = ''.join(candidate)
        # Score: count common English words
        words = re.findall(r'[a-zA-Z]+', candidate)
        common = {"the", "and", "is", "are", "there", "no", "with", "it", "in", "of", "to", "a", "i", "you", "he", "she", "we", "they", "me", "my", "your", "his", "her", "our", "their", "this", "that", "these", "those", "what", "which", "who", "whom", "when", "where", "why", "how", "not", "but", "or", "if", "then", "than", "so", "as", "at", "by", "for", "from", "up", "out", "off", "over", "under", "again", "further", "once", "here", "all", "any", "both", "each", "few", "more", "most", "other", "some", "such", "only", "own", "same", "too", "very", "can", "will", "just", "should", "now", "about", "into", "through", "during", "before", "after", "above", "below", "between", "while", "also", "well", "really", "quite", "rather", "still", "yet", "already", "always", "never", "often", "sometimes", "usually", "maybe", "perhaps", "certainly", "definitely", "actually", "indeed", "truly", "honestly", "obviously", "clearly", "simply", "basically", "essentially", "mainly", "chiefly", "largely", "mostly", "partly", "partially", "wholly", "entirely", "completely", "fully", "thoroughly", "utterly", "totally", "perfectly", "exactly", "precisely", "strictly", "narrowly", "barely", "scarcely", "hardly", "rarely", "seldom", "occasionally", "periodically", "regularly", "frequently", "commonly", "generally", "typically", "normally", "ordinarily", "usually", "typically", "commonly", "generally", "frequently", "often", "regularly", "consistently", "continuously", "constantly", "perpetually", "eternally", "forever", "always", "never", "sometimes", "occasionally", "rarely", "seldom", "hardly", "barely", "scarcely", "merely", "simply", "just", "only", "purely", "merely", "solely", "exclusively", "entirely", "wholly", "completely", "fully", "thoroughly", "utterly", "totally", "absolutely", "perfectly", "exactly", "precisely", "strictly", "narrowly", "clearly", "evidently", "obviously", "apparently", "seemingly", "visibly", "plainly", "manifestly", "patently", "evidently", "obviously", "clearly", "plainly", "manifestly", "patently", "apparently", "seemingly", "visibly", "audibly", "tangibly", "concretely", "specifically", "particularly", "especially", "notably", "remarkably", "strikingly", "surprisingly", "amazingly", "incredibly", "unbelievably", "extraordinarily", "exceptionally", "unusually", "uncommonly", "rarely", "seldom", "hardly", "barely", "scarcely", "merely", "simply", "just", "only", "purely", "merely", "solely", "exclusively", "entirely", "wholly", "completely", "fully", "thoroughly", "utterly", "totally", "absolutely", "perfectly", "exactly", "precisely", "strictly", "narrowly"}
        score = sum(1 for w in words if w.lower() in common)
        if score > best_score:
            best_score = score
            best = candidate
    return best


def _reverse_words(text):
    """Reverse a comma-separated list of words."""
    words = [w.strip() for w in text.split(',') if w.strip()]
    return ', '.join(reversed(words))


def _dice_probability(rolls, target):
    """Calculate probability of rolling at least target with given dice."""
    dice = []
    for part in re.findall(r'(\d+)d(\d+)', rolls):
        count, sides = int(part[0]), int(part[1])
        dice.extend([sides] * count)
    
    if not dice:
        return "0/1"
    
    max_sum = sum(dice)
    min_sum = len(dice)
    
    dp = [0] * (max_sum + 1)
    dp[0] = 1
    
    for die in dice:
        new_dp = [0] * (max_sum + 1)
        for s in range(len(dp)):
            if dp[s] == 0:
                continue
            for face in range(1, die + 1):
                new_dp[s + face] += dp[s]
        dp = new_dp
    
    total = sum(dp)
    favorable = sum(dp[s] for s in range(target, max_sum + 1))
    
    g = gcd(favorable, total)
    return f"{favorable // g}/{total // g}"


def _convert_base(number_str, from_base, to_base):
    """Convert a number from one base to another."""
    # Convert to integer first
    try:
        n = int(number_str, from_base)
    except ValueError:
        # Try parsing manually
        n = 0
        for c in number_str:
            if c.isdigit():
                d = int(c)
            else:
                d = ord(c.lower()) - ord('a') + 10
            n = n * from_base + d
    
    if n == 0:
        return "0"
    
    digits = string.digits + string.ascii_lowercase
    result = ""
    while n > 0:
        result = digits[n % to_base] + result
        n //= to_base
    
    return result


def _min_swaps_alternating(s):
    """Minimum swaps to make binary string alternating."""
    n = len(s)
    ones = s.count('1')
    zeros = n - ones
    
    # For even length: need equal ones and zeros
    # For odd length: difference of 1
    if n % 2 == 0:
        if ones != zeros:
            return -1
        # Try both patterns: 0101... and 1010...
        # Count mismatches for each pattern
        # For pattern starting with 0: positions 0,2,4... should be 0, 1,3,5... should be 1
        # For pattern starting with 1: positions 0,2,4... should be 1, 1,3,5... should be 0
        # The number of swaps needed = number of misplaced 1s (or 0s)
        # Count 1s in even positions and 1s in odd positions
        ones_even = sum(1 for i, c in enumerate(s) if i % 2 == 0 and c == '1')
        ones_odd = sum(1 for i, c in enumerate(s) if i % 2 == 1 and c == '1')
        # For pattern 0101: even positions should be 0, so ones_even are misplaced
        # For pattern 1010: odd positions should be 0, so ones_odd are misplaced
        return min(ones_even, ones_odd)
    else:
        # Odd length: one pattern has one more of one digit
        if abs(ones - zeros) != 1:
            return -1
        # The majority digit goes in even positions (0, 2, 4, ...)
        # If ones > zeros, ones should be in even positions
        # If zeros > ones, zeros should be in even positions
        if ones > zeros:
            # ones in even positions
            misplaced = sum(1 for i, c in enumerate(s) if i % 2 == 0 and c != '1')
            # Actually, count how many 1s are in odd positions
            misplaced_ones_odd = sum(1 for i, c in enumerate(s) if i % 2 == 1 and c == '1')
            return misplaced_ones_odd
        else:
            # zeros in even positions
            misplaced_zeros_odd = sum(1 for i, c in enumerate(s) if i % 2 == 1 and c == '0')
            return misplaced_zeros_odd


def _colleagues(task):
    """Try to solve colleague/relationship problems."""
    # This is complex; try to have the model write code
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()
    
    # 1. Caesar cipher
    if "caesar" in task_lower or "decrypt" in task_lower or "cipher" in task_lower:
        m = re.search(r'[:"“]([A-Z\s]+)[."”]?', task)
        if not m:
            m = re.search(r'caesar cipher text:\s*(.+?)(?:\.|$)', task, re.IGNORECASE)
        if m:
            cipher_text = m.group(1).strip().rstrip('.')
            return _try_caesar(cipher_text)
        return env.small(task + "\n\nDecrypt this Caesar cipher. Reply with only the decrypted text.")
    
    # 2. Reverse words
    if "reverse" in task_lower and "list of words" in task_lower:
        m = re.search(r'reverse this list of words:\s*(.+?)(?:\n|$)', task, re.IGNORECASE)
        if m:
            words_str = m.group(1).strip()
            return _reverse_words(words_str)
    
    # 3. Dice probability
    if "dice" in task_lower or "odds" in task_lower or "probability" in task_lower:
        m = re.search(r'(\d+d\d+(?:,\s*\d+d\d+)*)', task)
        if m:
            rolls = m.group(1)
            m2 = re.search(r'(\d+)\s*or\s*higher', task, re.IGNORECASE)
            if m2:
                target = int(m2.group(1))
                return _dice_probability(rolls, target)
    
    # 4. Base conversion
    if "base" in task_lower and "convert" in task_lower:
        m = re.search(r'base[-\s]*(\d+)', task, re.IGNORECASE)
        m2 = re.search(r'base[-\s]*(\d+)', task[m.end():] if m else task, re.IGNORECASE)
        if m and m2:
            from_base = int(m.group(1))
            to_base = int(m2.group(1))
            # Find the number
            m3 = re.search(r'(?:number|value)\s+(\S+?)(?:\s|to|$)', task, re.IGNORECASE)
            if m3:
                num_str = m3.group(1)
                return _convert_base(num_str, from_base, to_base)
    
    # 5. Binary alternating
    if "alternating" in task_lower and "binary" in task_lower:
        m = re.search(r'([01]+)', task)
        if m:
            return str(_min_swaps_alternating(m.group(1)))
    
    # 6. General: use small model to write Python code
    result = _solve_with_code(task, env)
    if result:
        return result
    
    # 7. Fallback: ask small model directly
    prompt = task + "\n\nSolve this step by step. If you need to compute something, write a short Python program. Reply with only the final answer."
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Check if the reply contains a Python block
    if "```" in reply:
        code_match = re.search(r'```(?:python)?\s*(.*?)```', reply, re.DOTALL)
        if code_match:
            code = code_match.group(1).strip()
            result = _run_python_code(code, env)
            if result:
                return result
    
    # Extract answer from reply
    # Look for the last line that looks like an answer
    lines = [l.strip() for l in reply.strip().split('\n') if l.strip()]
    if lines:
        # Try last few lines
        for line in reversed(lines[-3:]):
            line_clean = re.sub(r'^(final answer|answer|result|output|the answer is|the result is)[:\s]*', '', line, flags=re.IGNORECASE)
            line_clean = line_clean.strip().rstrip('.').strip()
            if line_clean:
                # Check if it's mostly a number or short answer
                if re.match(r'^-?\d+\.?\d*$', line_clean):
                    return line_clean
                if re.match(r'^-?\d+/\d+$', line_clean):
                    return line_clean
                # If it's short, return it
                if len(line_clean) < 50:
                    return line_clean
    
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    error_summary = "General"
    if wrong:
        error_types = set()
        for r in wrong:
            tl = r["task"].lower()
            if "caesar" in tl or "decrypt" in tl:
                error_types.add("Caesar cipher")
            elif "reverse" in tl and "words" in tl:
                error_types.add("Word reversal")
            elif "dice" in tl or "probability" in tl:
                error_types.add("Dice probability")
            elif "base" in tl and "convert" in tl:
                error_types.add("Base conversion")
            elif "alternating" in tl:
                error_types.add("Binary alternating")
            elif "colleague" in tl or "relationship" in tl:
                error_types.add("Relationship")
            else:
                error_types.add("General")
        error_summary = ", ".join(error_types)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\n"
        + "ERROR TYPES: " + error_summary + "\n\n"
        + "SOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey improvements to make:\n"
        + "1. For any computational task, have the small model write a Python program that prints ONLY the answer, then execute it.\n"
        + "2. Robustly extract the final answer: look for the last number or short answer in the response.\n"
        + "3. Add specific solvers for: base conversion, binary alternating swaps, stock/percentage problems.\n"
        + "4. For word problems with numbers, always prefer executing Python code over trusting the model's mental math.\n"
        + "5. Keep the Caesar cipher, word reversal, and dice probability solvers.\n"
        + "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
