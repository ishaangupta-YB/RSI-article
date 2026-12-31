
"""Version 1: Use Python for computation tasks, small model for reasoning."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try without language tag
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()
    
    # Try to detect if this is a computation task that Python can handle
    # Base conversion
    if "base" in task_lower and ("convert" in task_lower or "base-" in task_lower):
        return solve_base_conversion(task, env)
    
    # Hex/binary arithmetic
    if any(kw in task for kw in ["0x", "0X", "<<", ">>", "&", "|", "^", "hexidecimal", "hexadecimal", "hex "]):
        return solve_hex_arithmetic(task, env)
    
    # Binary string swaps
    if "binary string" in task_lower and "swap" in task_lower:
        return solve_binary_swaps(task, env)
    
    # General math/computation: try Python first
    # Look for patterns that suggest arithmetic
    import re
    has_math = bool(re.search(r'\d+\s*[+\-*/^%]\s*\d+', task)) or \
               bool(re.search(r'\(.*\d.*\)', task)) or \
               "compute" in task_lower or "calculate" in task_lower or \
               "what is" in task_lower or "evaluate" in task_lower
    
    if has_math:
        result = try_python_computation(task, env)
        if result is not None:
            return result
    
    # For reasoning tasks, use the small model
    return env.small(task + "\n\nThink step by step. Reply with only the final answer, no explanation.")


def solve_base_conversion(task, env):
    """Handle base conversion tasks using Python."""
    import re
    # Find the number to convert and the bases
    # Pattern: "base-X number N to base-Y" or similar
    m = re.search(r'base[- ]?(\d+)\s+number\s+(\S+)\s+to\s+base[- ]?(\d+)', task, re.IGNORECASE)
    if not m:
        m = re.search(r'convert.*?base[- ]?(\d+).*?(\S+).*?base[- ]?(\d+)', task, re.IGNORECASE)
    if not m:
        m = re.search(r'(\d+)\s+base.*?(\d+).*?to\s+base\s*(\d+)', task, re.IGNORECASE)
    
    if m:
        # The groups might be in different orders, let's be more careful
        pass
    
    # More robust: find all numbers mentioned
    # Look for "base-X" and "base-Y" patterns
    base_matches = re.findall(r'base[- ]?(\d+)', task, re.IGNORECASE)
    
    # Find the number to convert (not the base numbers)
    # The number is usually not preceded by "base"
    all_numbers = re.findall(r'\b(\d+)\b', task)
    
    if len(base_matches) >= 2:
        from_base = int(base_matches[0])
        to_base = int(base_matches[1])
        
        # Find the number to convert - it's the one that's not a base
        # Usually it appears between or after the base mentions
        # Let's find all standalone numbers
        # Remove base numbers from consideration
        number_to_convert = None
        for num in all_numbers:
            if num not in [str(from_base), str(to_base)]:
                number_to_convert = num
                break
        
        if number_to_convert is None and all_numbers:
            number_to_convert = all_numbers[0]
        
        if number_to_convert is not None:
            code = f"""
def to_base(n, base):
    if n == 0:
        return '0'
    digits = []
    while n > 0:
        digits.append(n % base)
        n //= base
    chars = '0123456789abcdefghijklmnopqrstuvwxyz'
    return ''.join(chars[d] for d in reversed(digits))

def from_base(s, base):
    chars = '0123456789abcdefghijklmnopqrstuvwxyz'
    result = 0
    for c in s:
        result = result * base + chars.index(c)
    return result

n = from_base('{number_to_convert}', {from_base})
print(to_base(n, {to_base}))
"""
            res = env.python(code)
            if "stdout" in res and res["stdout"].strip():
                return res["stdout"].strip()
    
    # Fallback
    return env.small(task + "\n\nReply with only the final answer.")


def solve_hex_arithmetic(task, env):
    """Handle hex arithmetic tasks using Python."""
    import re
    # Extract the expression
    # Look for expressions with hex numbers
    # Find the expression part
    expr_match = re.search(r'[（(]?\s*((?:0[xX][0-9a-fA-F]+\s*(?:[+\-*/^&|<>]=?|<<|>>)?\s*)+)\s*[)）]?', task)
    
    if expr_match:
        expr = expr_match.group(1).strip()
        # Clean up the expression
        # Replace common operators
        code = f"""
expr = """ + repr(expr) + f"""
# Convert to Python expression
expr = expr.replace('<<', '<<')
expr = expr.replace('>>', '>>')
# Try to evaluate
try:
    result = eval(expr)
    # Check if we should output as hex
    if isinstance(result, int):
        if result < 0:
            print(f'-0x{abs(result):x}')
        else:
            print(f'0x{result:x}')
    else:
        print(result)
except Exception as e:
    print(f'ERROR: {e}')
"""
        res = env.python(code)
        if "stdout" in res and res["stdout"].strip() and "ERROR" not in res["stdout"]:
            return res["stdout"].strip()
    
    # Fallback: let Python figure it out
    code = f"""
import re
task = """ + repr(task) + f"""
# Find hex expressions
# Look for patterns like (0x... + 0x...) << 0x...
# Extract the main expression
lines = task.split('\\n')
for line in lines:
    line = line.strip()
    if '0x' in line and any(op in line for op in ['+', '-', '*', '/', '<<', '>>', '&', '|', '^']):
        # This might be the expression
        # Remove surrounding text
        # Find the expression
        m = re.search(r'[（(]\\s*(0[xX][0-9a-fA-F]+\\s*(?:[+\\-*/^&|<>]=?|<<|>>)?\\s*(?:0[xX][0-9a-fA-F]+\\s*(?:[+\\-*/^&|<>]=?|<<|>>)?\\s*)*)\\s*[)）]', line)
        if m:
            expr = m.group(1)
            try:
                result = eval(expr)
                if isinstance(result, int):
                    if result < 0:
                        print(f'-0x{abs(result):x}')
                    else:
                        print(f'0x{result:x}')
            except:
                pass
            break
"""
    res = env.python(code)
    if "stdout" in res and res["stdout"].strip():
        return res["stdout"].strip()
    
    # Final fallback
    return env.small(task + "\n\nReply with only the final answer in hex.")


def solve_binary_swaps(task, env):
    """Handle binary string alternating swaps using Python."""
    import re
    # Find the binary string
    m = re.search(r'[\s:]\s*([01]+)\s*$', task)
    if not m:
        m = re.search(r'([01]{3,})', task)
    
    if m:
        s = m.group(1)
        code = f"""
s = '{s}'
n = len(s)

# Count 0s and 1s
zeros = s.count('0')
ones = s.count('1')

# For alternating, we need either:
# Pattern 1: 0,1,0,1,... (starts with 0)
# Pattern 2: 1,0,1,0,... (starts with 1)

# If n is even, zeros must equal ones
# If n is odd, one count is (n+1)//2 and other is n//2

def min_swaps(s):
    n = len(s)
    zeros = s.count('0')
    ones = s.count('1')
    
    # Two possible patterns
    # Pattern starting with '0': positions 0,2,4,... should be '0'
    # Pattern starting with '1': positions 0,2,4,... should be '1'
    
    def swaps_for_pattern(start_char):
        # start_char is '0' or '1', the char at even positions
        other_char = '1' if start_char == '0' else '0'
        swaps = 0
        for i in range(n):
            expected = start_char if i % 2 == 0 else other_char
            if s[i] != expected:
                swaps += 1
        return swaps // 2  # Each swap fixes 2 mismatches
    
    # Check if pattern is valid
    # For pattern starting with '0': even positions need '0', odd need '1'
    # Number of '0's needed at even positions: (n+1)//2 if n odd, n//2 if n even
    # Actually, let's just check if the counts match
    
    # Pattern 0,1,0,1...: zeros at even indices, ones at odd
    # Even indices: 0,2,4,... count = (n+1)//2
    # Odd indices: 1,3,5,... count = n//2
    even_count = (n + 1) // 2
    odd_count = n // 2
    
    valid_patterns = []
    
    # Pattern starting with '0': needs even_count zeros and odd_count ones
    if zeros == even_count and ones == odd_count:
        valid_patterns.append('0')
    
    # Pattern starting with '1': needs odd_count zeros and even_count ones
    if zeros == odd_count and ones == even_count:
        valid_patterns.append('1')
    
    if not valid_patterns:
        return -1
    
    min_swaps = min(swaps_for_pattern(p) for p in valid_patterns)
    return min_swaps

print(min_swaps(s))
"""
        res = env.python(code)
        if "stdout" in res and res["stdout"].strip():
            return res["stdout"].strip()
    
    # Fallback
    return env.small(task + "\n\nReply with only the final answer.")


def try_python_computation(task, env):
    """Try to solve the task using Python computation."""
    import re
    
    # Try to find a mathematical expression
    # Look for expressions with numbers and operators
    # Common patterns: "What is X + Y?", "Calculate X * Y", etc.
    
    # Try to extract a simple arithmetic expression
    expr_patterns = [
        r'([0-9\s+\-*/().^%]+)',
        r'what is\s+(.+?)\?',
        r'calculate\s+(.+?)\?',
        r'compute\s+(.+?)\?',
    ]
    
    for pattern in expr_patterns:
        m = re.search(pattern, task, re.IGNORECASE)
        if m:
            expr = m.group(1).strip().rstrip('?').strip()
            # Clean up the expression
            expr = expr.replace('×', '*').replace('÷', '/').replace('−', '-')
            expr = expr.replace('^', '**')
            
            # Try to evaluate
            code = f"""
try:
    result = eval(""" + repr(expr) + f""")
    if isinstance(result, float) and result == int(result):
        print(int(result))
    else:
        print(result)
except Exception as e:
    print("ERROR")
"""
            res = env.python(code)
            if "stdout" in res and res["stdout"].strip() and res["stdout"].strip() != "ERROR":
                return res["stdout"].strip()
    
    return None


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Key insight: Use env.python() for any task involving arithmetic, computation, or pattern matching. "
        "Only use env.small() for pure reasoning/language tasks. "
        "Always prefer writing a Python program to solve the task rather than asking the small model to compute.\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
