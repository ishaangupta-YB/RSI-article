
"""Version 1: Use Python execution for computation-heavy tasks."""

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


def try_caesar(task):
    """Try to solve Caesar cipher tasks."""
    import re
    m = re.search(r'(?:cipher|encrypted|decrypt)[^:]*:\s*(.+?)(?:\.|Provide|$)', task, re.I)
    if not m:
        return None
    ct = m.group(1).strip()
    if not re.match(r'^[A-Za-z\s]+$', ct):
        return None
    # Try all shifts, score by English-ness
    common_words = ['the', 'and', 'for', 'was', 'with', 'that', 'this', 'from', 'have', 'had', 'not', 'are', 'but', 'you', 'all', 'can', 'her', 'was', 'one', 'our', 'out', 'has', 'his', 'how', 'man', 'new', 'now', 'old', 'see', 'two', 'way', 'who', 'did', 'its', 'let', 'say', 'she', 'too', 'use']
    best_score = -1
    best_pt = None
    for shift in range(26):
        pt = []
        for c in ct:
            if c.isalpha():
                base = ord('A') if c.isupper() else ord('a')
                pt.append(chr((ord(c) - base - shift) % 26 + base))
            else:
                pt.append(c)
        pt_s = ''.join(pt)
        words = re.findall(r'[a-z]+', pt_s.lower())
        score = sum(1 for w in words if w in common_words) * 10 + len([w for w in words if len(w) >= 4])
        if score > best_score:
            best_score = score
            best_pt = pt_s
    if best_score >= 10:
        return best_pt
    return None


def try_base_convert(task):
    """Try base conversion tasks."""
    import re
    m = re.search(r'convert\s+(?:the\s+)?(?:binary|hex|octal|decimal)?\s*number\s+([0-9a-fA-F]+)\s*to\s+base[-\s]*(\d+)', task, re.I)
    if not m:
        # Try another pattern
        m = re.search(r'convert\s+([0-9a-fA-F]+)\s+from\s+base[-\s]*(\d+)\s+to\s+base[-\s]*(\d+)', task, re.I)
        if m:
            num, from_base, to_base = m.group(1), int(m.group(2)), int(m.group(3))
            try:
                val = int(num, from_base)
                if to_base <= 10:
                    return str(val) if val == 0 else _to_base(val, to_base, False)
                else:
                    return _to_base(val, to_base, True)
            except:
                return None
        return None
    num_str, to_base = m.group(1), int(m.group(2))
    # Detect source base from context
    from_base = 2  # default
    if re.search(r'binary', task, re.I): from_base = 2
    elif re.search(r'hex', task, re.I): from_base = 16
    elif re.search(r'octal', task, re.I): from_base = 8
    elif re.search(r'decimal', task, re.I): from_base = 10
    elif re.search(r'base[-\s]*(\d+)', task, re.I):
        bm = re.search(r'from\s+(?:base[-\s]*)?(\d+)', task, re.I)
        if bm: from_base = int(bm.group(1))
    try:
        val = int(num_str, from_base)
        if to_base <= 10:
            return str(val) if val == 0 else _to_base(val, to_base, False)
        else:
            return _to_base(val, to_base, True)
    except:
        return None


def _to_base(n, base, use_letters):
    if n == 0: return "0"
    digits = []
    while n > 0:
        d = n % base
        if d < 10:
            digits.append(str(d))
        elif use_letters:
            digits.append(chr(ord('a') + d - 10))
        else:
            digits.append(str(d))
        n //= base
    return ''.join(reversed(digits))


def try_dice_prob(task):
    """Try dice probability tasks."""
    import re, itertools
    m = re.search(r'dice:\s*([\d]+d[\d,\s]+)', task)
    if not m:
        return None
    dice_str = m.group(1)
    dice = []
    for part in dice_str.split(','):
        part = part.strip()
        dm = re.match(r'(\d+)d(\d+)', part)
        if dm:
            count, sides = int(dm.group(1)), int(dm.group(2))
            for _ in range(count):
                dice.append(sides)
    if not dice:
        return None
    # Find target
    tm = re.search(r'(\d+)\s+or\s+(higher|lower|above|below)', task, re.I)
    if not tm:
        return None
    target = int(tm.group(1))
    direction = tm.group(2).lower()
    
    from math import gcd
    total = 1
    for s in dice: total *= s
    
    favorable = 0
    for combo in itertools.product(*[range(1, s+1) for s in dice]):
        s = sum(combo)
        if direction in ('higher', 'above') and s >= target:
            favorable += 1
        elif direction in ('lower', 'below') and s <= target:
            favorable += 1
    
    if favorable == 0:
        return "0"
    g = gcd(favorable, total)
    return f"{favorable//g}/{total//g}"


def try_word_problem(task):
    """Try to solve simple word problems by extracting numbers and pattern."""
    import re
    # Look for patterns like "X jars ... each ... Y cookies ... how many Z"
    # Simple multiplication/division patterns
    numbers = re.findall(r'\b(\d+)\b', task)
    if len(numbers) < 2:
        return None
    
    # Ask the small model to write a Python expression
    prompt = (
        "Extract a Python expression to solve this word problem.\n"
        "The expression should use only the numbers given and basic arithmetic.\n"
        "Reply with ONLY a Python expression, no explanation.\n\n"
        "Problem: " + task + "\n\n"
        "Numbers found: " + str(numbers) + "\n"
        "Expression:"
    )
    return None  # We'll handle this differently


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()
    
    # Caesar cipher
    if 'caesar' in task_lower or 'decrypt' in task_lower or 'cipher' in task_lower:
        result = try_caesar(task)
        if result:
            return result
    
    # Base conversion
    if 'convert' in task_lower and 'base' in task_lower:
        result = try_base_convert(task)
        if result:
            return result
    
    # Dice probability
    if 'dice' in task_lower or re.search(r'\d+d\d+', task):
        result = try_dice_prob(task)
        if result:
            return result
    
    # For arithmetic word problems, use Python to compute
    if re.search(r'\bhow many\b|\bwhat is\b|\bcalculate\b|\btotal\b', task_lower):
        # Ask small model to write Python code
        code_prompt = (
            "Write a Python expression that solves this problem. "
            "Use only basic arithmetic (+, -, *, /, //, %, **). "
            "Reply with ONLY the expression, nothing else.\n\n"
            "Problem: " + task
        )
        expr = env.small(code_prompt, max_tokens=100).strip()
        # Clean up
        expr = expr.strip('`').strip()
        if expr.startswith('python'):
            expr = expr[6:].strip()
        try:
            # Validate it's a reasonable expression
            if re.match(r'^[\d\s\+\-\*\/\(\)\.%\*]+$', expr):
                result = eval(expr)
                if isinstance(result, float) and result == int(result):
                    result = int(result)
                return str(result)
        except:
            pass
    
    # Fallback: ask small model directly
    import re
    return env.small(task + "\n\nReply with only the final answer.", max_tokens=200)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) + 
        (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKEY INSIGHT: The small model is bad at arithmetic. Use env.python() to compute answers programmatically whenever possible. "
        "Extract parameters from the task text, then compute with code.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
