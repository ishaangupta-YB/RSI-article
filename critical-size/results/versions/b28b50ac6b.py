
"""Version 1: Use Python for deterministic tasks, better prompts for reasoning."""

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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()
    
    # Try to detect task type and use Python for deterministic tasks
    
    # Check if it's a simple string manipulation task
    if "spell" in task_lower and "backward" in task_lower:
        # Extract the word to reverse
        lines = task.strip().split('\n')
        # Look for the word - usually in the last line or after "example:"
        for line in lines:
            if "->" in line:
                # Find the word after the last colon or at the end
                parts = line.split()
                # The word is usually the last token
                word = parts[-1].strip()
                return word[::-1]
        # Try to find the word
        import re
        match = re.search(r'([a-zA-Z]+)\s*$', task.strip())
        if match:
            return match.group(1)[::-1]
    
    # Check for Caesar cipher
    if "caesar" in task_lower or "decrypt" in task_lower or "cipher" in task_lower:
        # Try all shifts and see which produces readable English
        # Extract the cipher text
        lines = task.strip().split('\n')
        cipher_text = ""
        for line in lines:
            if any(c.isalpha() for c in line) and not line.startswith("Decrypt") and not line.startswith("Provide"):
                # Check if it looks like cipher text (mostly uppercase)
                alpha_chars = [c for c in line if c.isalpha()]
                if alpha_chars and sum(1 for c in alpha_chars if c.isupper()) > len(alpha_chars) * 0.5:
                    cipher_text = line
                    break
        if not cipher_text:
            # Try last line with uppercase
            for line in reversed(lines):
                alpha_chars = [c for c in line if c.isalpha()]
                if alpha_chars and sum(1 for c in alpha_chars if c.isupper()) > len(alpha_chars) * 0.5:
                    cipher_text = line
                    break
        
        if cipher_text:
            # Try all 26 shifts
            best_shift = 0
            best_score = -1
            for shift in range(26):
                decrypted = ""
                for c in cipher_text:
                    if c.isalpha():
                        base = ord('A') if c.isupper() else ord('a')
                        decrypted += chr((ord(c) - base - shift) % 26 + base)
                    else:
                        decrypted += c
                # Score: count common English words
                words = decrypted.lower().split()
                score = sum(1 for w in words if w in {'the', 'and', 'for', 'of', 'to', 'in', 'a', 'is', 'was', 'are', 'be', 'that', 'it', 'with', 'or', 'not', 'on', 'as', 'by', 'at', 'from', 'this', 'which', 'their', 'they', 'had', 'has', 'have', 'his', 'her', 'him', 'he', 'she', 'we', 'you', 'our', 'out', 'but', 'all', 'can', 'will', 'would', 'should', 'could', 'may', 'might', 'must', 'shall', 'do', 'does', 'did', 'done', 'doing', 'been', 'being', 'am', 'were', 'been', 'than', 'then', 'so', 'if', 'when', 'where', 'how', 'what', 'who', 'whom', 'whose', 'why', 'such', 'each', 'every', 'no', 'nor', 'neither', 'either', 'both', 'few', 'more', 'most', 'other', 'some', 'any', 'only', 'own', 'same', 'too', 'very', 'just', 'now', 'here', 'there', 'up', 'down', 'over', 'under', 'again', 'further', 'after', 'before', 'between', 'into', 'through', 'during', 'above', 'below', 'to', 'from', 'up', 'down', 'in', 'out', 'on', 'off', 'over', 'under', 'again', 'further', 'once', 'and', 'but', 'or', 'nor', 'for', 'yet', 'so', 'both', 'either', 'neither', 'each', 'every', 'no', 'none', 'all', 'any', 'some', 'such', 'few', 'many', 'much', 'more', 'most', 'other', 'another', 'same', 'own', 'my', 'your', 'his', 'her', 'its', 'our', 'their', 'me', 'him', 'us', 'them', 'i', 'you', 'he', 'she', 'it', 'we', 'they', 'who', 'whom', 'which', 'that', 'these', 'those', 'this', 'here', 'there', 'when', 'where', 'why', 'how', 'what', 'into', 'onto', 'upon', 'about', 'against', 'between', 'among', 'through', 'during', 'before', 'after', 'above', 'below', 'to', 'from', 'up', 'down', 'in', 'out', 'on', 'off', 'over', 'under', 'again', 'further', 'once', 'if', 'then', 'else', 'than', 'so', 'as', 'at', 'by', 'for', 'with', 'without', 'within', 'without', 'across', 'around', 'along', 'along', 'beside', 'beyond', 'behind', 'in', 'front', 'near', 'opposite', 'toward', 'towards', 'away', 'back', 'forward', 'ahead', 'behind', 'back', 'forward', 'ahead', 'back', 'forward', 'ahead', 'back', 'forward', 'ahead', 'back', 'forward', 'ahead'})
                if score > best_score:
                    best_score = score
                    best_shift = shift
            # Apply best shift
            decrypted = ""
            for c in cipher_text:
                if c.isalpha():
                    base = ord('A') if c.isupper() else ord('a')
                    decrypted += chr((ord(c) - base - best_shift) % 26 + base)
                else:
                    decrypted += c
            return decrypted
    
    # Check for binary string alternating swaps
    if "binary string" in task_lower and "alternating" in task_lower and "swap" in task_lower:
        # Extract the binary string
        import re
        match = re.search(r'([01]+)', task)
        if match:
            s = match.group(1)
            # Calculate minimum swaps
            # Two possible alternating patterns: 0101... or 1010...
            def min_swaps(s, target):
                # Count mismatches at even positions and odd positions
                even_mismatch = 0
                odd_mismatch = 0
                for i, (c, t) in enumerate(zip(s, target)):
                    if c != t:
                        if i % 2 == 0:
                            even_mismatch += 1
                        else:
                            odd_mismatch += 1
                # Each swap fixes one even and one odd mismatch
                if even_mismatch != odd_mismatch:
                    return float('inf')
                return even_mismatch
            
            n = len(s)
            target1 = ''.join('01'[i % 2] for i in range(n))
            target2 = ''.join('10'[i % 2] for i in range(n))
            ans = min(min_swaps(s, target1), min_swaps(s, target2))
            return str(int(ans)) if ans != float('inf') else "-1"
    
    # Check for family relationship
    if "related to" in task_lower or "relationship" in task_lower:
        # Use small model with a very specific prompt
        prompt = task + "\n\nThink step by step. Trace the family relationships carefully. The answer should be a single word like 'daughter', 'son', 'mother', 'father', 'sister', 'brother', 'aunt', 'uncle', 'cousin', 'grandmother', 'grandfather', 'niece', 'nephew', 'wife', 'husband', 'parent', 'child', 'spouse'.\n\nReply with ONLY the single word answer."
        return env.small(prompt, temperature=0.0, max_tokens=50)
    
    # Default: use small model with a clear prompt
    prompt = task + "\n\nThink carefully. Reply with only the final answer, no explanation."
    return env.small(prompt, temperature=0.0, max_tokens=200)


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
        + "\n\nKey insight: The small model is unreliable for arithmetic, algorithms, and complex reasoning. Use env.python() to run Python code for deterministic tasks. Detect task type from keywords and use appropriate strategy.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
