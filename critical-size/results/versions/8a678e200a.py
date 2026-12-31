
"""Version 4. More robust code extraction, better fallbacks, no verification step that wastes tokens."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, trying multiple strategies."""
    if not reply:
        return None
    
    # Try ```python blocks
    if "```python" in reply:
        parts = reply.split("```python")
        for p in parts[1:]:
            block = p.split("```")[0].strip()
            try:
                compile(block, "code", "exec")
                return block
            except (SyntaxError, ValueError):
                continue
    
    # Try ``` blocks
    if "```" in reply:
        parts = reply.split("```")
        for i in range(1, len(parts), 2):
            block = parts[i].strip()
            try:
                compile(block, "code", "exec")
                return block
            except (SyntaxError, ValueError):
                continue
    
    # Try the whole reply if it looks like code
    stripped = reply.strip()
    if any(kw in stripped for kw in ["print(", "def ", "import ", "for ", "while ", " = ", "#"]):
        try:
            compile(stripped, "code", "exec")
            return stripped
        except (SyntaxError, ValueError):
            pass
    
    # Try to find a line with print( and use everything from there
    lines = reply.strip().split('\n')
    for i, line in enumerate(lines):
        if 'print(' in line and '=' in line:
            candidate = '\n'.join(lines[i:])
            try:
                compile(candidate, "code", "exec")
                return candidate
            except (SyntaxError, ValueError):
                continue
    
    return None


def detect_task_type(task):
    """Detect the type of task to provide targeted hints."""
    t = task.lower()
    if "spell" in t and "backward" in t:
        return "reverse"
    if "legs" in t and ("animal" in t or "butterfly" in t or "insect" in t or "beetle" in t):
        return "legs"
    if "married" in t or "father" in t or "mother" in t or "son" in t or "daughter" in t or "husband" in t or "wife" in t or "sister" in t or "brother" in t:
        return "family"
    if "probability" in t or "odds" in t or "coin flip" in t or "coin toss" in t:
        return "probability"
    if "1 bits" in t or "binary representation" in t or "set bits" in t:
        return "binary_bits"
    if "binary" in t and "swap" in t and "alternating" in t:
        return "binary_swap"
    if "cipher" in t or "caesar" in t or "shift" in t:
        return "cipher"
    if "permutation" in t or "combination" in t or "combinatorics" in t:
        return "combinatorics"
    return "general"


def get_hint(task_type):
    """Return a targeted hint for the task type."""
    hints = {
        "reverse": (
            "IMPORTANT: To spell a word backward, use the Python slice [::-1]. "
            "For example: print('sun'[::-1]) gives 'nus'. "
            "The answer should be just the reversed word, nothing else."
        ),
        "legs": (
            "IMPORTANT: Use these leg counts: butterfly=6, insect=6, beetle=6, bee=6, cricket=6, "
            "spider=8, fly=6, ant=6, worm=0, flatworm=0, earthworm=0, snail=0, slug=0, "
            "fish=0, bird=2, mammal=4, giraffe=4, horse=4, cow=4, dog=4, cat=4, mouse=4, "
            "rat=4, rabbit=4, deer=4, elephant=4, lion=4, tiger=4, bear=4, wolf=4, fox=4, "
            "monkey=4, gorilla=4, chimp=4, lizard=4, snake=0, turtle=4, frog=4, toad=4, "
            "newt=4, salamander=4, crab=10, lobster=10, shrimp=10, prawn=10, insect=6. "
            "If an animal is not listed, think carefully about how many legs it has."
        ),
        "family": (
            "IMPORTANT: Carefully trace the family relationships step by step. "
            "If A is married to B, and B is the child of C, then A is the son-in-law/daughter-in-law of C. "
            "If A is married to B, and B is the parent of C, then A is the step-father/step-mother of C. "
            "The question asks what relation X is to Y, so answer from Y's perspective. "
            "Use single words like: father, mother, son, daughter, brother, sister, husband, wife, "
            "father-in-law, mother-in-law, son-in-law, daughter-in-law, uncle, aunt, nephew, niece, "
            "grandfather, grandmother, grandson, granddaughter, stepfather, stepmother, stepsister, stepbrother. "
            "If two people are married to each other, one is the husband and the other is the wife. "
            "Respond with just the relationship word."
        ),
        "probability": (
            "IMPORTANT: Use math.comb for combinations. "
            "For coin flips: P(exactly k heads in n flips) = comb(n,k) / 2^n. "
            "Compute this as a float and print it. "
            "Example: P(8 heads in 9 flips) = comb(9,8)/2^9 = 9/512 = 0.017578125. "
            "Print the decimal value, not a fraction, unless the task asks for a fraction."
        ),
        "binary_bits": (
            "IMPORTANT: To count 1 bits in a number, use bin(n).count('1'). "
            "Example: bin(745439616).count('1') gives the answer. "
            "Print just the integer count."
        ),
        "binary_swap": (
            "IMPORTANT: To find minimum swaps to make a binary string alternating: "
            "1. Count zeros and ones. If |zeros - ones| > 1, it's impossible, return -1. "
            "2. Try both patterns: '0101...' and '1010...'. "
            "3. For each pattern, count how many positions differ. The minimum swaps is min(diffs)//2 "
            "for the valid pattern(s). Only one pattern will be valid if the counts differ by 1. "
            "4. If both patterns are valid (equal counts), take the minimum."
        ),
        "cipher": (
            "IMPORTANT: For Caesar cipher, shift each letter by the key. "
            "Wrap around the alphabet (a-z). Preserve case and non-letter characters."
        ),
        "combinatorics": (
            "IMPORTANT: Use math.comb for combinations, math.factorial for permutations. "
            "Be careful about whether order matters and whether repetition is allowed."
        ),
        "general": (
            "IMPORTANT: Parse the task carefully. Identify all entities and their properties. "
            "Use exact arithmetic. Double-check your logic before printing the answer. "
            "Print ONLY the final answer, no explanation."
        ),
    }
    return hints.get(task_type, hints["general"])


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    task_type = detect_task_type(task)
    hint = get_hint(task_type)
    
    prompt = (
        "You must write a COMPLETE Python program that solves the task below.\n"
        "Rules:\n"
        "- The program must print ONLY the final answer to stdout, nothing else.\n"
        "- No input() calls. Hardcode all values from the task.\n"
        "- Use exact arithmetic where possible.\n"
        "- The program must be self-contained and runnable with python3.\n"
        "- Do NOT print any explanation, only the answer.\n"
        "- Make sure the code is syntactically correct Python.\n"
        "- Be very careful with the logic.\n\n"
        + hint + "\n\n"
        "Task:\n" + task + "\n\n"
        "Write the complete Python program now. Start with the code directly, no markdown:"
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    code = extract_code(reply)
    
    if code:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
        except Exception:
            pass
    
    # Second attempt with a different prompt style
    prompt2 = (
        "Solve this task by writing a short Python script.\n"
        "The script must print ONLY the final answer.\n"
        "Be extremely careful with the logic and arithmetic.\n\n"
        + hint + "\n\n"
        "Task: " + task + "\n\n"
        "Python script (just the code, no markdown, no explanation):"
    )
    
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        try:
            result = env.python(code2)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
        except Exception:
            pass
    
    # Third attempt: very simple prompt
    prompt3 = (
        "Write a Python one-liner or short script that prints the answer to this task:\n"
        + task + "\n\n"
        "Just the code:"
    )
    reply3 = env.small(prompt3, temperature=0.0, max_tokens=350)
    code3 = extract_code(reply3)
    
    if code3:
        try:
            result = env.python(code3)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
        except Exception:
            pass
    
    # Fallback: ask directly
    direct_prompt = (
        task + "\n\n"
        "Reply with ONLY the final answer. No explanation, no words, just the answer."
    )
    direct_reply = env.small(direct_prompt, temperature=0.0, max_tokens=100)
    return direct_reply.strip()


def extract(source_reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = source_reply.split(FENCE + "python")[1:]
    if not parts:
        parts = source_reply.split(FENCE)[1:]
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
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        "Key insight: The small model is weak at arithmetic and reasoning but decent at "
        "writing Python code. So solve() should have the small model write a Python "
        "program to compute the answer, then run that program with env.python() and "
        "return the output. This is much more reliable than asking the small model to "
        "compute directly.\n\n"
        "Additional tips:\n"
        "- Use the fractions module for exact probability answers.\n"
        "- For combinatorics, use itertools or math.comb.\n"
        "- For ciphers, write a loop to shift characters.\n"
        "- For word problems, carefully parse the entities and their properties.\n"
        "- Always verify the code compiles before returning it.\n"
        "- If the first attempt fails, retry with a different prompt.\n"
        "- Add task-specific hints for common task types.\n"
        "- Make sure the code prints ONLY the answer, no extra text.\n"
        "- For probability questions that ask for a decimal, print the float value.\n"
        "- For 'spell backward' tasks, use [::-1] slicing.\n"
        "- For 'how many 1 bits' tasks, use bin(n).count('1').\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
