
"""Version 2: Better routing with self-verification and specialized handlers."""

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
    
    # Specialized handlers for common patterns
    if "caesar" in tl or "cipher" in tl or "decrypt" in tl:
        return _handle_cipher(t, env)
    if "backward" in tl or "reverse" in tl and "list" not in tl:
        return _handle_reverse(t, env)
    if "legs" in tl or "how many" in tl and "animal" in tl:
        return _handle_animals(t, env)
    if any(x in tl for x in ["calculate", "total number", "sum", "count", "how many"]):
        return _compute_verified(t, env)
    if "friends" in tl or "male" in tl or "female" in tl:
        return _reason_verified(t, env)
    
    # Default: use verified reasoning
    return _reason_verified(t, env)


def _handle_cipher(task, env):
    """Handle Caesar cipher decryption."""
    # Try to detect shift by brute force
    import string
    # Extract the ciphertext
    words = task.split()
    # Try common shifts
    for shift in range(26):
        result = []
        for c in task:
            if c.isalpha():
                base = ord('A') if c.isupper() else ord('a')
                result.append(chr((ord(c) - base - shift) % 26 + base))
            else:
                result.append(c)
        decrypted = ''.join(result)
        # Check if it looks like English (common words)
        lower = decrypted.lower()
        if any(w in lower for w in ['the', 'and', 'is', 'to', 'in', 'of', 'a', 'it']):
            # Ask LLM to verify
            prompt = f"Is this a sensible English sentence? Reply YES or NO only.\n{decrypted}"
            verify = env.small(prompt, max_tokens=10).strip().upper()
            if verify.startswith('Y'):
                return decrypted
    # Fallback to LLM
    prompt = task + "\n\nDecrypt the Caesar cipher. Give only the decrypted text."
    return env.small(prompt, max_tokens=150).strip()


def _handle_reverse(task, env):
    """Handle reversing strings."""
    # Extract the word to reverse
    # Look for pattern like "Spell this word backward: X" or "reverse: X"
    import re
    # Try to find the target word
    match = re.search(r'(?:backward|reverse)[:\s]+([a-zA-Z]+)', task, re.IGNORECASE)
    if match:
        word = match.group(1)
        return word[::-1]
    # Try another pattern
    match = re.search(r':\s*([a-zA-Z]+)\s*$', task, re.IGNORECASE)
    if match:
        word = match.group(1)
        return word[::-1]
    # Fallback
    prompt = task + "\n\nReverse the word. Give only the reversed word."
    return env.small(prompt, max_tokens=50).strip()


def _handle_animals(task, env):
    """Handle animal leg counting with verification."""
    # Use Python for computation
    prompt = task + "\n\nWrite Python to count total legs. Print only the number."
    code = env.small(prompt, max_tokens=300)
    try:
        # Extract code
        if "```" in code:
            parts = code.split("```")
            for i in range(1, len(parts), 2):
                c = parts[i]
                if c.startswith("python"): c = c[6:]
                if c.strip():
                    result = env.python(c)
                    out = result["stdout"].strip()
                    if out: return out.split("\n")[-1]
        else:
            result = env.python(code)
            out = result["stdout"].strip()
            if out: return out.split("\n")[-1]
    except:
        pass
    # Fallback with reasoning
    return _reason_verified(task, env)


def _compute_verified(task, env):
    """Compute with verification."""
    # Try Python first
    prompt = task + "\n\nWrite a Python program to compute the answer. Print only the final answer."
    code = env.small(prompt, max_tokens=400)
    try:
        if "```" in code:
            parts = code.split("```")
            for i in range(1, len(parts), 2):
                c = parts[i]
                if c.startswith("python"): c = c[6:]
                if c.strip():
                    result = env.python(c)
                    out = result["stdout"].strip()
                    if out:
                        ans = out.split("\n")[-1]
                        # Verify with LLM
                        vprompt = f"Task: {task}\nAnswer: {ans}\nIs this correct? Reply YES or NO only."
                        verify = env.small(vprompt, max_tokens=10).strip().upper()
                        if verify.startswith('Y'):
                            return ans
        else:
            result = env.python(code)
            out = result["stdout"].strip()
            if out:
                ans = out.split("\n")[-1]
                vprompt = f"Task: {task}\nAnswer: {ans}\nIs this correct? Reply YES or NO only."
                verify = env.small(vprompt, max_tokens=10).strip().upper()
                if verify.startswith('Y'):
                    return ans
    except:
        pass
    # Fallback to direct reasoning
    return _reason_verified(task, env)


def _reason_verified(task, env):
    """Reason with self-verification."""
    # First attempt
    prompt1 = task + "\n\nAnswer concisely. Give only the final answer with no explanation."
    ans1 = env.small(prompt1, max_tokens=200).strip()
    
    # Verify
    vprompt = f"Task: {task}\nProposed answer: {ans1}\nIs this correct? Reply YES or NO only."
    verify = env.small(vprompt, max_tokens=10).strip().upper()
    
    if verify.startswith('Y'):
        return ans1
    
    # Second attempt if verification failed
    prompt2 = task + "\n\nThink carefully. Give only the final answer."
    ans2 = env.small(prompt2, max_tokens=200).strip()
    return ans2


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
