
"""Version 4. More robust code extraction, better hints, ratio support, format awareness."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, trying multiple strategies."""
    # Strategy 1: ```python ... ```
    if "```python" in reply:
        parts = reply.split("```python")
        for p in parts[1:]:
            block = p.split("```")[0].strip()
            try:
                compile(block, "code", "exec")
                return block
            except (SyntaxError, ValueError):
                continue
    # Strategy 2: ``` ... ```
    if "```" in reply:
        parts = reply.split("```")
        for i in range(1, len(parts), 2):
            block = parts[i].strip()
            try:
                compile(block, "code", "exec")
                return block
            except (SyntaxError, ValueError):
                continue
    # Strategy 3: The whole reply might be code
    stripped = reply.strip()
    if stripped and any(kw in stripped for kw in ["print(", "def ", "import ", "for ", "while ", " = ", "#"]):
        try:
            compile(stripped, "code", "exec")
            return stripped
        except (SyntaxError, ValueError):
            pass
    # Strategy 4: Try to find a line that looks like a print statement and grab from there
    lines = reply.strip().split("\n")
    for i, line in enumerate(lines):
        if "print(" in line and line.strip():
            candidate = "\n".join(lines[i:])
            try:
                compile(candidate, "code", "exec")
                return candidate
            except (SyntaxError, ValueError):
                continue
    return None


def detect_task_type(task):
    """Detect the type of task to provide targeted hints."""
    t = task.lower()
    if "legs" in t and ("animal" in t or "butterfly" in t or "insect" in t or "beetle" in t or "spider" in t):
        return "legs"
    if any(w in t for w in ["relation", "married", "father", "mother", "son", "daughter", "uncle", "aunt", "nephew", "niece", "grandfather", "grandmother", "husband", "wife", "brother", "sister", "step"]):
        return "family"
    if "binary" in t and "swap" in t and "alternating" in t:
        return "binary_swap"
    if "cipher" in t or "caesar" in t:
        return "cipher"
    if "permutation" in t or "combination" in t or "combinatorics" in t:
        return "combinatorics"
    if "ratio" in t or ("of" in t and ":" in t):
        return "ratio"
    if "coin flip" in t or "coin toss" in t or ("heads" in t and "tails" in t) or ("heads" in t and "flips" in t):
        return "coin_flip"
    if "dice" in t or "die" in t or "probability" in t or "odds" in t or "fraction" in t:
        return "probability"
    return "general"


def get_hint(task_type):
    """Return a targeted hint for the task type."""
    hints = {
        "legs": (
            "IMPORTANT: Use these leg counts: butterfly=6, insect=6, beetle=6, bee=6, cricket=6, "
            "spider=8, fly=6, ant=6, worm=0, flatworm=0, earthworm=0, snail=0, slug=0, "
            "fish=0, bird=2, mammal=4, giraffe=4, horse=4, cow=4, dog=4, cat=4, mouse=4, "
            "rat=4, rabbit=4, deer=4, elephant=4, lion=4, tiger=4, bear=4, wolf=4, fox=4, "
            "monkey=4, gorilla=4, chimp=4, lizard=4, snake=0, turtle=4, frog=4, toad=4, "
            "newt=4, salamander=4, crab=10, lobster=10, shrimp=10, prawn=10. "
            "If an animal is not listed, think carefully about how many legs it has."
        ),
        "family": (
            "IMPORTANT: Carefully trace the family relationships step by step. "
            "The question asks what relation X is to Y, so answer from Y's perspective. "
            "Use single words like: father, mother, son, daughter, brother, sister, husband, wife, "
            "father-in-law, mother-in-law, son-in-law, daughter-in-law, uncle, aunt, nephew, niece, "
            "grandfather, grandmother, grandson, granddaughter, stepfather, stepmother."
        ),
        "binary_swap": (
            "IMPORTANT: To find minimum swaps to make a binary string alternating: "
            "1. Count zeros and ones. If abs(zeros - ones) > 1, print -1. "
            "2. Try pattern1 = '0101...' and pattern2 = '1010...' of the same length. "
            "3. For each pattern, count the number of positions where s[i] != pattern[i]. "
            "   The number of swaps needed for that pattern is mismatches // 2. "
            "4. Only consider patterns that are valid: pattern1 is valid if zeros >= ones, "
            "   pattern2 is valid if ones >= zeros. If both are valid, take the min. "
            "   If only one is valid, use that one. Print the integer result."
        ),
        "cipher": (
            "IMPORTANT: For Caesar cipher, shift each letter by the key. "
            "Wrap around the alphabet (a-z). Preserve case and non-letter characters."
        ),
        "combinatorics": (
            "IMPORTANT: Use math.comb for combinations, math.factorial for permutations. "
            "Be careful about whether order matters and whether repetition is allowed."
        ),
        "ratio": (
            "IMPORTANT: If the ratio is a:b and the total is T, then the value for the first part is T * a / (a + b). "
            "Use integer arithmetic if the result should be an integer. Print just the number."
        ),
        "coin_flip": (
            "IMPORTANT: For coin flips, use math.comb(n, k) / (2 ** n) to get the probability. "
            "Print the answer as a decimal (not a fraction) unless the task explicitly asks for a fraction. "
            "Use print(math.comb(n, k) / (2 ** n)) to get the decimal."
        ),
        "probability": (
            "IMPORTANT: Use itertools.product to enumerate all outcomes. "
            "For dice like 1dN, the values range from 1 to N. "
            "Count favorable outcomes over total outcomes. "
            "If the task asks for a 'reduced fraction', use fractions.Fraction and print str(frac). "
            "If the task asks for a probability or decimal, print the float value. "
            "Be careful: use product to generate all tuples of die rolls, sum them, and count how many meet the condition."
        ),
        "general": (
            "IMPORTANT: Parse the task carefully. Identify all entities and their properties. "
            "Use exact arithmetic where possible. Double-check your logic before printing the answer. "
            "Check if the task asks for a fraction, decimal, or integer, and format accordingly."
        ),
    }
    return hints.get(task_type, hints["general"])


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    task_type = detect_task_type(task)
    hint = get_hint(task_type)
    
    # Determine output format hint
    t_lower = task.lower()
    if "reduced fraction" in t_lower or "fraction" in t_lower:
        format_hint = "Print the answer as a reduced fraction like '3/4'. Use fractions.Fraction."
    elif "decimal" in t_lower or "probability" in t_lower or "odds" in t_lower:
        format_hint = "Print the answer as a decimal number."
    else:
        format_hint = "Print just the final answer, no units, no explanation."
    
    prompt = (
        "Write a COMPLETE Python program that solves the task below.\n"
        "The program must print ONLY the final answer to stdout. No other output.\n"
        "No input() calls. Hardcode all values from the task.\n"
        "The program must be self-contained and runnable with python3.\n"
        "Make sure the code is syntactically correct.\n"
        "Be very careful with the logic. Double-check each step.\n\n"
        + hint + "\n\n"
        + format_hint + "\n\n"
        "Task:\n" + task + "\n\n"
        "Write the complete Python program now. Output ONLY the code, no explanation:"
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
        "Be extremely careful with the logic and arithmetic.\n"
        + hint + "\n\n"
        + format_hint + "\n\n"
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
    
    # Fallback: ask directly
    direct_prompt = (
        task + "\n\n"
        "Think step by step very carefully, then reply with ONLY the final answer. No explanation, no units."
    )
    direct_reply = env.small(direct_prompt, temperature=0.0, max_tokens=200)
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
        "- Check the task for output format requirements (fraction, decimal, integer).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
