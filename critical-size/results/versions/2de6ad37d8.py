
"""Version 2: Pattern-specific solvers + robust Python verification + answer formatting."""

import re
from itertools import product
from math import gcd
from fractions import Fraction

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")
        if len(parts) >= 2:
            code = parts[1].split(FENCE)[0].strip()
            if code:
                return code
    elif "```" in reply:
        parts = reply.split("```")
        if len(parts) >= 2:
            code = parts[1].strip()
            if code.startswith("python"):
                code = code[6:].strip()
            if code:
                return code
    # Try to find any code-like block
    lines = reply.split('\n')
    code_lines = []
    in_code = False
    for line in lines:
        if '```' in line:
            if in_code:
                break
            in_code = True
            continue
        if in_code:
            code_lines.append(line)
    if code_lines:
        return '\n'.join(code_lines)
    return None


def run_python(env, code):
    """Run Python code and return stdout stripped."""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return stdout
    except Exception:
        pass
    return None


def solve_hex_arithmetic(task, env):
    """Handle hex arithmetic expressions."""
    # Extract the hex expression
    match = re.search(r'\((.+?)\)', task)
    if not match:
        match = re.search(r'((?:0x[0-9a-fA-F]+\s*[*+\-/\(<>\|\&\^~\s]+)+)', task)
    if not match:
        return None
    
    expr = match.group(1).strip()
    # Convert to Python expression
    # Replace << and >> with Python shifts, ensure 0x prefixes
    py_expr = expr.replace('<<', ' << ').replace('>>', ' >> ')
    
    code = f"""
import re
expr = "{py_expr}"
# Evaluate hex expression
try:
    result = eval(expr)
    if result >= 0:
        print("0x" + format(result, 'x'))
    else:
        # Negative: format as -0x...
        print("-0x" + format(-result, 'x'))
except Exception as e:
    print("ERROR:" + str(e))
"""
    return run_python(env, code)


def solve_binary_swaps(task, env):
    """Handle binary string alternating swaps problem."""
    # Extract the binary string
    match = re.search(r'([01]{3,})', task)
    if not match:
        return None
    
    s = match.group(1)
    n = len(s)
    
    code = f"""
s = "{s}"
n = len(s)

def min_swaps(s):
    n = len(s)
    # Try pattern starting with 0: 010101...
    # Try pattern starting with 1: 101010...
    
    def count_swaps(target_pattern):
        # Count mismatches
        ones_mismatch = 0  # positions where s has 1 but target has 0
        zeros_mismatch = 0  # positions where s has 0 but target has 1
        for i, c in enumerate(s):
            target = target_pattern[i]
            if c != target:
                if c == '1':
                    ones_mismatch += 1
                else:
                    zeros_mismatch += 1
        # Each swap fixes one 1-mismatch and one 0-mismatch
        if ones_mismatch != zeros_mismatch:
            return -1
        return ones_mismatch
    
    # Pattern 0: starts with 0
    pattern0 = '01' * (n // 2 + 1)
    # Pattern 1: starts with 1
    pattern1 = '10' * (n // 2 + 1)
    
    r0 = count_swaps(pattern0[:n])
    r1 = count_swaps(pattern1[:n])
    
    if r0 == -1 and r1 == -1:
        return -1
    elif r0 == -1:
        return r1
    elif r1 == -1:
        return r0
    else:
        return min(r0, r1)

print(min_swaps(s))
"""
    return run_python(env, code)


def solve_reverse_words(task, env):
    """Handle reverse list of words."""
    # Find the list of words
    # Pattern: "Reverse this list of words: word1, word2, ..."
    match = re.search(r'words:\s*(.+?)(?:\n|$)', task)
    if match:
        words_str = match.group(1).strip()
        words = [w.strip() for w in words_str.split(',')]
        words.reverse()
        return ', '.join(words)
    
    # Try other patterns
    match = re.search(r'list of words:\s*(.+?)(?:\n|$)', task)
    if match:
        words_str = match.group(1).strip()
        words = [w.strip() for w in words_str.split(',')]
        words.reverse()
        return ', '.join(words)
    
    return None


def solve_dice_probability(task, env):
    """Handle dice probability problems."""
    # Extract dice specifications
    dice_matches = re.findall(r'(\d+)d(\d+)', task)
    if not dice_matches:
        return None
    
    dice = [(int(a), int(b)) for a, b in dice_matches]
    
    # Extract threshold
    threshold_match = re.search(r'(\d+)\s*(?:or higher|or more|or above)', task)
    if not threshold_match:
        threshold_match = re.search(r'rolling\s+(\d+)', task)
    if not threshold_match:
        return None
    
    threshold = int(threshold_match.group(1))
    
    code = f"""
from math import gcd
from itertools import product

dice = {dice}
threshold = {threshold}

# Total number of outcomes
total = 1
for a, b in dice:
    total *= b

# Count favorable outcomes (sum >= threshold)
favorable = 0
# Use dynamic programming for efficiency
# dp[i][s] = number of ways to get sum s using first i dice
max_sum = sum(b for a, b in dice)
min_sum = len(dice)  # minimum roll is 1 per die

dp = [[0] * (max_sum + 1) for _ in range(len(dice) + 1)]
dp[0][0] = 1

for i, (a, b) in enumerate(dice):
    for s in range(max_sum + 1):
        if dp[i][s] == 0:
            continue
        for roll in range(1, b + 1):
            if s + roll <= max_sum:
                dp[i + 1][s + roll] += dp[i][s]

for s in range(threshold, max_sum + 1):
    favorable += dp[len(dice)][s]

# Reduce fraction
g = gcd(favorable, total)
num = favorable // g
den = total // g
print(f"{num}/{den}")
"""
    return run_python(env, code)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Try pattern-specific solvers first
    result = None
    
    # Check for hex arithmetic
    if '0x' in task and ('<<' in task or '>>' in task or '*' in task or '+' in task or '-' in task or '/' in task):
        result = solve_hex_arithmetic(task, env)
    
    # Check for binary string swaps
    if 'binary string' in task.lower() and 'alternating' in task.lower():
        result = solve_binary_swaps(task, env)
    
    # Check for reverse words
    if 'reverse' in task.lower() and 'words' in task.lower():
        result = solve_reverse_words(task, env)
    
    # Check for dice probability
    if 'dice' in task.lower() and ('odds' in task.lower() or 'probability' in task.lower() or 'fraction' in task.lower()):
        result = solve_dice_probability(task, env)
    
    # If a pattern-specific solver returned a result, use it
    if result is not None:
        return result.strip()
    
    # General approach: ask small model to write Python code
    prompt = (
        "You are a helpful assistant. Write a Python program that solves the following task. "
        "The program should print only the final answer (a number or short string), nothing else. "
        "Use only standard library. Be careful with arithmetic and logic.\n\n"
        "TASK:\n" + task + "\n\n"
        "Write a Python script that computes and prints the answer. "
        "Do not print any explanation, only the answer."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    code = extract_code(reply)
    
    if code:
        result = run_python(env, code)
        if result:
            return result
    
    # Second attempt with different prompt
    prompt2 = (
        "Solve this task by writing a Python program. The program must print ONLY the answer.\n\n"
        "TASK: " + task + "\n\n"
        "Write the Python code now. Start with 'import' statements if needed, then compute and print the answer."
    )
    
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        result = run_python(env, code2)
        if result:
            return result
    
    # Fallback: ask small model directly
    reply3 = env.small(
        task + "\n\nReply with only the final answer. No explanation, no extra words.",
        temperature=0.0,
        max_tokens=50
    )
    return reply3.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey insights for improving solve():\n"
        "1. Add more pattern-specific solvers for common task types (hex math, binary strings, word reversal, dice, etc.)\n"
        "2. The small model is bad at arithmetic and reasoning. Always have it write a Python program that does the computation.\n"
        "3. For word problems, the Python program should encode the logic explicitly.\n"
        "4. Make the prompt to the small model very explicit about what the Python program should do.\n"
        "5. If the first attempt fails, try a different prompt or approach.\n"
        "6. Consider using env.python to verify answers or do calculations directly.\n"
        "7. Pay attention to formatting: hex needs 0x prefix, fractions need proper reduction, etc.\n"
        "8. For counting/combinatorics problems, use dynamic programming or itertools in the Python program.\n"
        "9. Always verify that the answer format matches the expected format (e.g., negative hex as -0x3 not two's complement).\n"
        "10. If a pattern-specific solver returns None, fall back to the general approach.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt)
    
    # Extract the code
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")
        if len(parts) >= 2:
            code = parts[1].split(FENCE)[0].strip()
            if code and "def solve" in code:
                return code
    
    # Fallback: return the current source
    return source
