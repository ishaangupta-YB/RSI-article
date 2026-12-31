
"""Version 2: Always try Python first, build real solvers for common tasks."""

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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.strip()
    tl = t.lower()
    
    # Try built-in solvers for known task types
    for solver in [_caesar, _base_convert, _legs, _count_words, _reverse, _palindrome]:
        result = solver(t)
        if result is not None:
            return result
    
    # For anything that might involve computation, try Python first
    if _looks_computational(t):
        result = _try_python(t, env)
        if result is not None:
            return result
    
    # Fall back to LLM reasoning
    return _reason(t, env)


def _caesar(task):
    """Solve Caesar cipher tasks."""
    tl = task.lower()
    if "caesar" not in tl and "decrypt" not in tl:
        return None
    
    # Extract the ciphertext (uppercase letters in quotes or after colon)
    import re
    # Find quoted text or text after "cipher text:"
    match = re.search(r'["\']([A-Z\s]+)["\']', task)
    if not match:
        match = re.search(r'cipher text:\s*([A-Z\s]+)', task, re.I)
    if not match:
        match = re.search(r'([A-Z]{2,}(?:\s+[A-Z]{2,})+)', task)
    if not match:
        return None
    
    cipher = match.group(1).strip()
    
    # Try all shifts, pick the one with most common English words
    best = None
    best_score = -1
    common_words = {'the', 'was', 'in', 'of', 'to', 'and', 'a', 'is', 'it', 'for', 'on', 'with', 'as', 'at', 'by', 'from', 'or', 'an', 'be', 'this', 'that', 'have', 'were', 'been', 'has', 'had', 'they', 'you', 'we', 'he', 'she', 'his', 'her', 'their', 'our', 'your', 'will', 'would', 'could', 'should', 'can', 'may', 'might', 'shall', 'must', 'do', 'does', 'did', 'done', 'there', 'here', 'when', 'where', 'what', 'which', 'who', 'whom', 'how', 'all', 'each', 'every', 'both', 'few', 'more', 'most', 'other', 'some', 'such', 'no', 'nor', 'not', 'only', 'own', 'same', 'so', 'than', 'too', 'very', 'just', 'because', 'but', 'and', 'or', 'if', 'then', 'else', 'while', 'for', 'about', 'against', 'between', 'through', 'during', 'before', 'after', 'above', 'below', 'up', 'down', 'out', 'off', 'over', 'under', 'again', 'further', 'once'}
    
    for shift in range(26):
        decrypted = ""
        for ch in cipher:
            if ch.isalpha():
                base = ord('A') if ch.isupper() else ord('a')
                decrypted += chr((ord(ch) - base - shift) % 26 + base)
            else:
                decrypted += ch
        
        words = decrypted.lower().split()
        score = sum(1 for w in words if w in common_words)
        if score > best_score:
            best_score = score
            best = decrypted
    
    return best


def _base_convert(task):
    """Convert between bases."""
    import re
    tl = task.lower()
    if "base-" not in tl and "base " not in tl:
        return None
    
    # Pattern: convert base-X number N to base-Y
    match = re.search(r'base-(\d+)\s+(\S+)\s+to\s+base-(\d+)', tl)
    if not match:
        match = re.search(r'convert\s+(\S+)\s+from\s+base-(\d+)\s+to\s+base-(\d+)', tl)
        if match:
            num, from_base, to_base = match.group(1), int(match.group(2)), int(match.group(3))
        else:
            return None
    else:
        from_base, num, to_base = int(match.group(1)), match.group(2), int(match.group(3))
    
    try:
        # Convert from source base to decimal
        decimal = int(num, from_base)
        if decimal == 0:
            return "0"
        
        # Convert decimal to target base
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        if to_base > 36:
            return None
        
        result = ""
        n = decimal
        while n > 0:
            result = digits[n % to_base] + result
            n //= to_base
        
        return result
    except:
        return None


def _legs(task):
    """Count animal legs."""
    import re
    tl = task.lower()
    if "legs" not in tl or "how many" not in tl:
        return None
    
    # Known leg counts
    leg_counts = {
        'spider': 8, 'octopus': 8, 'beetle': 6, 'ant': 6, 'bee': 6, 'fly': 6,
        'cat': 4, 'dog': 4, 'horse': 4, 'cow': 4, 'lion': 4, 'tiger': 4,
        'elephant': 4, 'deer': 4, 'sheep': 4, 'goat': 4, 'pig': 4,
        'human': 2, 'person': 2, 'man': 2, 'woman': 2, 'bird': 2,
        'snake': 0, 'fish': 0, 'worm': 0
    }
    
    # Find patterns like "5 beetles, 10 lions"
    matches = re.findall(r'(\d+)\s+([a-z]+)', tl)
    if not matches:
        return None
    
    total = 0
    found_any = False
    for count_str, animal in matches:
        count = int(count_str)
        # Singularize
        animal_singular = animal.rstrip('s')
        if animal_singular.endswith('ie'):
            animal_singular = animal_singular[:-2] + 'y'
        elif animal.endswith('es') and animal_singular + 'e' in leg_counts:
            animal_singular = animal_singular + 'e'
        
        legs = leg_counts.get(animal_singular) or leg_counts.get(animal)
        if legs is None:
            # Try common variations
            for key in leg_counts:
                if animal.startswith(key) or key.startswith(animal_singular[:4]):
                    legs = leg_counts[key]
                    break
        
        if legs is not None:
            total += count * legs
            found_any = True
    
    return str(total) if found_any else None


def _count_words(task):
    """Count words/letters in text."""
    import re
    tl = task.lower()
    if "count" not in tl and "how many" not in tl:
        return None
    
    # Extract quoted text
    match = re.search(r'["\']([^"\']+)["\']', task)
    if not match:
        return None
    
    text = match.group(1)
    
    if "letter" in tl:
        if "unique" in tl or "distinct" in tl:
            return str(len(set(c for c in text if c.isalpha())))
        return str(sum(1 for c in text if c.isalpha()))
    elif "word" in tl:
        return str(len(text.split()))
    elif "vowel" in tl:
        return str(sum(1 for c in text.lower() if c in 'aeiou'))
    
    return None


def _reverse(task):
    """Reverse a string or list."""
    import re
    tl = task.lower()
    if "reverse" not in tl:
        return None
    
    # Reverse a list
    match = re.search(r'reverse\s+(?:this\s+)?(?:list\s+)?\[([^\]]+)\]', task, re.I)
    if match:
        items = [x.strip().strip('"\'') for x in match.group(1).split(',')]
        return str(items[::-1])
    
    # Reverse a string
    match = re.search(r'reverse\s+(?:this\s+)?(?:string\s+)?["\']([^"\']+)["\']', task, re.I)
    if match:
        return match.group(1)[::-1]
    
    return None


def _palindrome(task):
    """Check palindrome."""
    import re
    tl = task.lower()
    if "palindrome" not in tl:
        return None
    
    match = re.search(r'["\']([^"\']+)["\']', task)
    if not match:
        return None
    
    text = match.group(1)
    cleaned = ''.join(c.lower() for c in text if c.isalnum())
    
    if "is" in tl and ("a palindrome" in tl or "palindrome?" in tl):
        return "yes" if cleaned == cleaned[::-1] else "no"
    
    return None


def _looks_computational(task):
    """Heuristic: does this task likely need computation?"""
    tl = task.lower()
    indicators = [
        'calculate', 'compute', 'sum', 'total', 'product', 'difference',
        'convert', 'base-', 'reverse', 'count', 'how many', 'number',
        'fibonacci', 'factorial', 'prime', 'gcd', 'lcm', 'square', 'cube',
        'percent', 'average', 'mean', 'median', 'mode', 'sort', 'filter',
        'encrypt', 'decrypt', 'cipher', 'hash', 'encode', 'decode',
        'binary', 'hex', 'octal', 'roman', 'palindrome', 'anagram',
        'temperature', 'distance', 'speed', 'time', 'date', 'age',
        'price', 'cost', 'discount', 'tax', 'interest', 'loan',
        'area', 'volume', 'perimeter', 'circumference', 'radius'
    ]
    return any(x in tl for x in indicators)


def _try_python(task, env):
    """Ask LLM to write Python and run it."""
    prompt = task + "\n\nWrite a complete Python program that reads nothing and prints only the final answer to stdout. No input(), no explanation, just the computation and print()."
    
    try:
        code = env.small(prompt, max_tokens=400)
        
        # Extract code
        if "```" in code:
            parts = code.split("```")
            for i in range(1, len(parts), 2):
                c = parts[i]
                if c.startswith("python"): c = c[6:]
                if c.strip():
                    result = env.python(c)
                    out = result["stdout"].strip()
                    if out and not result["stderr"].strip():
                        return out.split("\n")[-1]
        else:
            result = env.python(code)
            out = result["stdout"].strip()
            if out and not result["stderr"].strip():
                return out.split("\n")[-1]
    except:
        pass
    
    return None


def _reason(task, env):
    """Use LLM for reasoning tasks."""
    prompt = task + "\n\nAnswer concisely. Give only the final answer with no explanation."
    return env.small(prompt, max_tokens=150).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
