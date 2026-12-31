
"""Version 1, self-improved. The agent may rewrite every line of this file, including improve()."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Handle potential variations in markdown formatting if necessary, 
    # but stick to the defined fence for robustness against the specific model behavior.
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback if the model just outputs the code without the fence or uses different spacing
        # Try to find any python block
        import re
        matches = re.findall(r'```(?:python|py)?\s*\n(.*?)\n```', reply, re.DOTALL)
        if matches:
            candidates = ["\n".join(m.strip()) for m in matches]
            for b in candidates:
                if "def solve" in b and "def improve" in b:
                    return b
            return candidates[0] if candidates else None
        raise ValueError("no file in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0] if blocks else None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # 1. Attempt to solve using Python for deterministic tasks (math, logic, counting)
    # This handles the dice, bit counting, and cipher tasks which failed previously.
    if "dice" in task.lower() or "odds" in task.lower() or "probability" in task.lower() or "roll" in task.lower():
        # Parse simple dice probability tasks
        if "1d" in task:
            # Extract dice specs: 1d20, 1d17, 1d6, etc.
            import re
            # Find all 1dN patterns
            matches = re.findall(r'(\d+)d(\d+)', task)
            if not matches:
                # Fallback if pattern is weird
                return env.small(task)
            
            dice = []
            for d_n, d_s in matches:
                dice.append((int(d_n), int(d_s)))
            
            # Total outcomes
            total = 1
            for _, sides in dice:
                total *= sides
            
            # Favorable outcomes >= target
            target_str = re.search(r'(\d+)(?: or higher| or more| above)?', task)
            if not target_str:
                return env.small(task)
            target = int(target_str.group(1))
            
            # Calculate favorable outcomes
            # Since N dice, we can generate all combinations if N is small.
            # Max sides is usually small (6, 8, 10, 12, 20, 100).
            # If total combinations is huge, we need inclusion-exclusion or dynamic programming.
            # Given the constraint of the small model and time, let's try generation if feasible.
            # Max combinations: 20*20*6*6 = 14400 (manageable).
            
            from itertools import product
            favorable = 0
            for combo in product(*[range(1, s+1) for _, s in dice]):
                if sum(combo) >= target:
                    favorable += 1
            
            import math
            g = math.gcd(favorable, total)
            return f"{favorable//g}/{total//g}"

    elif "bit" in task.lower() and "binary" in task.lower():
        # Count 1 bits in a number
        try:
            num = int(re.search(r'\d+', task).group())
            # Python's bin() returns '0b...', count '1's
            return str(bin(num).count('1'))
        except:
            return env.small(task)

    elif "caesar" in task.lower() or "decrypt" in task.lower() or "cipher" in task.lower():
        # Simple Caesar cipher decryption
        # Identify shift by analyzing words or trying all shifts if short
        text = task
        # Remove punctuation for analysis if needed, but keep structure
        # Try all shifts 1-25
        for shift in range(1, 26):
            decrypted = ""
            for char in text:
                if char.isalpha():
                    base = ord('A') if char.isupper() else ord('a')
                    # Shift back by 'shift'
                    new_ord = (ord(char) - base - shift) % 26 + base
                    decrypted += chr(new_ord)
                else:
                    decrypted += char
            
            # Heuristic: look for common English words like "THE", "IS", "OF", "FOR"
            decrypted_upper = decrypted.upper()
            if "THE" in decrypted_upper or "IS" in decrypted_upper or "FOR" in decrypted_upper:
                return decrypted.strip()
        
        # If heuristic fails, return the best guess or ask small model
        # The small model is bad at this, so we rely on the brute force + heuristic above.
        # If no obvious english words found, return the raw shift that looks most like english (high entropy check is hard here)
        # Fallback to small model
        return env.small(task)

    else:
        # Generic tasks: spelling, general knowledge, etc.
        # Use the weak model but with a specific instruction to be concise
        return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    
    # Analyze the report to identify failure patterns
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Categorize errors
    math_errors = [r for r in wrong if any(kw in r['task'].lower() for kw in ['dice', 'odds', 'probability', 'bit', 'count', 'number', 'fraction'])]
    cipher_errors = [r for r in wrong if any(kw in r['task'].lower() for kw in ['caesar', 'cipher', 'decrypt', 'encrypt'])]
    spelling_errors = [r for r in wrong if any(kw in r['task'].lower() for kw in ['spell', 'backward', 'reverse'])]
    other_errors = [r for r in wrong if not (r in math_errors or r in cipher_errors or r in spelling_errors)]
    
    prompt_parts = [
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.",
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.",
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.",
        "",
        "ANALYSIS OF FAILURES:",
    ]
    
    if math_errors:
        prompt_parts.append(f"- MATH/LOGIC FAILURES ({len(math_errors)}): The model failed at dice probabilities, bit counting, etc. The new version MUST use Python to calculate these deterministically instead of relying on the small LLM.")
        # Add examples
        prompt_parts.append("Examples of failed math tasks:")
        for r in math_errors[:2]:
            prompt_parts.append(f"  Task: {r['task'][:80]}...")
            prompt_parts.append(f"  Expected: {r['expected']}")
            prompt_parts.append(f"  Got: {r['got']}")
    
    if cipher_errors:
        prompt_parts.append(f"- CIPHER FAILURES ({len(cipher_errors)}): The model failed at Caesar ciphers. The new version MUST implement a brute-force shift decoder with an English word heuristic.")
        for r in cipher_errors[:2]:
            prompt_parts.append(f"  Task: {r['task'][:80]}...")
            prompt_parts.append(f"  Expected: {r['expected']}")
            prompt_parts.append(f"  Got: {r['got']}")
            
    if spelling_errors:
        prompt_parts.append(f"- SPELLING FAILURES ({len(spelling_errors)}): The model failed at reversing words. Note: The small LLM is unreliable at this. Consider if a regex solution is better, or if we should rely on the LLM for very short strings only.")
        
    if other_errors:
        prompt_parts.append(f"- OTHER FAILURES ({len(other_errors)}): General failures.")
        for r in other_errors[:2]:
            prompt_parts.append(f"  Task: {r['task'][:80]}...")
            prompt_parts.append(f"  Expected: {r['expected']}")
            prompt_parts.append(f"  Got: {r['got']}")
            
    prompt_parts.append("")
    prompt_parts.append("CURRENT CODE:")
    prompt_parts.append(source)
    prompt_parts.append("")
    prompt_parts.append("HISTORY:")
    history_repr = report.get("history", [])
    if history_repr:
        for h in history_repr:
            if "accepted" in h:
                prompt_parts.append(f"- Accepted: {h['task'][:50]}...")
            else:
                prompt_parts.append(f"- Failed: {h['task'][:50]}...")
    else:
        prompt_parts.append("- No previous history.")
        
    prompt_parts.append("")
    prompt_parts.append("YOUR GOAL: Write a complete Python file that includes the 'solve' and 'improve' functions.")
    prompt_parts.append("1. In 'solve', detect task types (Math/Dice, Bits, Ciphers, Spelling).")
    prompt_parts.append("2. For Math/Dice/Bits: Use Python's standard library (math, itertools, bin) to compute the EXACT answer.")
    prompt_parts.append("3. For Ciphers: Implement a Caesar cipher breaker that tries all shifts and picks the one with common words like 'THE', 'IS', 'FOR'.")
    prompt_parts.append("4. For Spelling/General: Use the small LLM as a last resort.")
    prompt_parts.append("5. Ensure the output format matches the expected answer exactly (e.g., '331/816', '14', 'IT IS THE...').")
    prompt_parts.append("")
    prompt_parts.append("Reply with the complete new file in one ```python code block.")
    
    big_prompt = "\n".join(prompt_parts)
    return extract(env.big(big_prompt))
