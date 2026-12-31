
"""Version 3. Better prompting with task-specific hints, verification step."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, trying multiple strategies."""
    if "```python" in reply:
        parts = reply.split("```python")
        for p in parts[1:]:
            block = p.split("```")[0].strip()
            try:
                compile(block, "code", "exec")
                return block
            except (SyntaxError, ValueError):
                continue
    if "```" in reply:
        parts = reply.split("```")
        for i in range(1, len(parts), 2):
            block = parts[i].strip()
            try:
                compile(block, "code", "exec")
                return block
            except (SyntaxError, ValueError):
                continue
    stripped = reply.strip()
    if any(kw in stripped for kw in ["print(", "def ", "import ", "for ", "while ", " = ", "#"]):
        try:
            compile(stripped, "code", "exec")
            return stripped
        except (SyntaxError, ValueError):
            pass
    return None


def detect_task_type(task):
    """Detect the type of task to provide targeted hints."""
    t = task.lower()
    if "legs" in t and ("animal" in t or "butterfly" in t or "insect" in t or "beetle" in t):
        return "legs"
    if "relation" in t or "married" in t or "father" in t or "mother" in t or "son" in t or "daughter" in t:
        return "family"
    if "dice" in t or "probability" in t or "odds" in t or "fraction" in t:
        return "probability"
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
            "grandfather, grandmother, grandson, granddaughter, stepfather, stepmother, stepsister, stepbrother."
        ),
        "probability": (
            "IMPORTANT: Use itertools.product to enumerate all outcomes. "
            "For dice like 1d20, 1d6, etc., the values range from 1 to the number of sides. "
            "Count favorable outcomes over total outcomes, then reduce the fraction using fractions.Fraction. "
            "Print the fraction in the form 'numerator/denominator'."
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
            "Use exact arithmetic. Double-check your logic before printing the answer."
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
        "- Use exact arithmetic where possible (fractions module for probabilities).\n"
        "- The program must be self-contained and runnable with python3.\n"
        "- Do NOT print any explanation, only the answer.\n"
        "- Make sure the code is syntactically correct Python.\n"
        "- Be very careful with the logic. Double-check each step.\n\n"
        + hint + "\n\n"
        "Task:\n" + task + "\n\n"
        "Write the complete Python program now. Start with the code directly:"
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    code = extract_code(reply)
    
    if code:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                # Verify the answer makes sense - ask the model to double-check
                verify_prompt = (
                    "You wrote this Python code to solve a task:\n"
                    + code + "\n\n"
                    "It produced this answer: " + stdout + "\n\n"
                    "Task: " + task + "\n\n"
                    "Is this answer correct? If not, write a corrected Python program that prints the right answer. "
                    "If it is correct, just reply: CORRECT\n"
                    "If not, write the corrected code:"
                )
                verify_reply = env.small(verify_prompt, temperature=0.0, max_tokens=350)
                if "CORRECT" not in verify_reply.upper():
                    # The model thinks it's wrong, so use the corrected code
                    corrected_code = extract_code(verify_reply)
                    if corrected_code:
                        try:
                            result2 = env.python(corrected_code)
                            stdout2 = result2.get("stdout", "").strip()
                            if stdout2:
                                return stdout2
                        except Exception:
                            pass
                return stdout
            if not result.get("stderr"):
                result2 = env.python(code)
                stdout2 = result2.get("stdout", "").strip()
                if stdout2:
                    return stdout2
        except Exception:
            pass
    
    # Second attempt with a different prompt style
    prompt2 = (
        "Solve this task by writing a short Python script.\n"
        "The script must print ONLY the final answer.\n"
        "Be extremely careful with the logic and arithmetic.\n\n"
        + hint + "\n\n"
        "Task: " + task + "\n\n"
        "Python script (just the code, no markdown):"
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
        "Think step by step very carefully, then reply with ONLY the final answer. No explanation."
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
        "- Add a verification step where the model double-checks its answer.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
