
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


def _extract_code(reply):
    """Extract Python code from a reply, trying various formats."""
    # Try ```python blocks
    for block in reply.split("```"):
        stripped = block.strip()
        if stripped.startswith("python"):
            code = stripped[6:].strip()
            if code:
                return code
    # Try any code block
    for block in reply.split("```"):
        stripped = block.strip()
        if stripped and not stripped.startswith("python"):
            if "print" in stripped or "def " in stripped or "import" in stripped:
                return stripped
    # Try to find code between common markers
    import re
    match = re.search(r'(?:^|\n)(import|print|def|from)\s.*?(?=\n\n|$)', reply, re.DOTALL)
    if match:
        return match.group(0).strip()
    return None


def _try_python_solve(task, env, attempt=1):
    """Ask the small model to write a Python program that solves the task, run it, return the result."""
    if attempt == 1:
        prompt = (
            "Write a short, correct Python program that solves this task exactly and prints ONLY the final answer.\n"
            "Rules:\n"
            "- Use only the standard library.\n"
            "- The program must compute the answer, not guess or hardcode it.\n"
            "- Print exactly one line that is the answer, with no extra text, labels, or punctuation.\n"
            "- For probabilities, return a reduced fraction like '1/60'.\n"
            "- For numbers, return just the number.\n"
            "- Be careful with the order of operations and subtraction.\n"
            "Wrap your entire response in a ```python code block containing only the program.\n\n"
            "TASK:\n" + task + "\n\n"
            "Write the Python program now:"
        )
    else:
        prompt = (
            "Solve this task by writing a Python program. The program must print ONLY the final answer.\n"
            "Think carefully about the logic. Do not guess.\n"
            "Use only the standard library. Print exactly one line.\n"
            "For fractions, reduce them. For numbers, no units.\n\n"
            "TASK:\n" + task + "\n\n"
            "```python\n"
            "# Your code here\n"
            "```"
        )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = _extract_code(reply)
    if code is None:
        return None
    # Clean up: remove any trailing comments or extra text
    lines = code.split('\n')
    cleaned_lines = []
    for line in lines:
        # Skip lines that are just comments after the main code
        if cleaned_lines and line.strip().startswith('#'):
            continue
        cleaned_lines.append(line)
    code = '\n'.join(cleaned_lines).strip()
    if not code:
        return None
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")
        if stdout:
            return stdout
    except Exception:
        pass
    return None


def _direct_answer(task, env):
    """Ask the small model for a direct answer with careful formatting instructions."""
    prompt = (
        "Answer this task. Reply with ONLY the final answer, nothing else.\n"
        "Do not add explanations, labels, or punctuation unless part of the answer.\n"
        "Preserve the exact case of any words.\n\n"
        "TASK:\n" + task
    )
    return env.small(prompt, temperature=0.0, max_tokens=100).strip()


def _looks_computational(task):
    """Heuristic: does this task need computation rather than just language manipulation?"""
    t = task.lower()
    computational_keywords = [
        "how many", "calculate", "compute", "probability", "what is the",
        "minimum number", "maximum number", "sum of", "product of",
        "bits", "binary representation", "swap", "sort", "count",
        "how long", "what number", "evaluate", "simplify",
        "gcd", "lcm", "factorial", "prime", "modulo", "mod ",
        "probability of", "expected value", "average", "odds",
        "dice", "roll", "sided", "fraction", "reduced",
        "yards", "miles", "meters", "km", "speed", "rate",
        "longer", "shorter", "faster", "slower", "difference",
        "sisters", "brothers", "how many", "does", "have",
    ]
    for kw in computational_keywords:
        if kw in t:
            return True
    # Check if it involves numbers and math operations
    import re
    if re.search(r'\d+\s*[-+*/^%]\s*\d+', task):
        return True
    if re.search(r'\d{3,}', task):  # large numbers likely need computation
        return True
    # If there are multiple numbers, likely computational
    numbers = re.findall(r'\d+', task)
    if len(numbers) >= 2:
        return True
    return False


def _verify_answer(task, answer, env):
    """Basic sanity check on the answer."""
    if not answer:
        return False
    # Check for obvious issues
    if answer.startswith('-') and 'longer' in task.lower() and 'shorter' not in task.lower():
        # If asking how much longer, answer should be positive
        return False
    if '/' in answer:
        # Check fraction is reduced
        try:
            parts = answer.split('/')
            if len(parts) == 2:
                num, den = int(parts[0]), int(parts[1])
                if den == 0:
                    return False
                from math import gcd
                if gcd(abs(num), den) > 1:
                    return False
        except:
            return False
    return True


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, try the Python approach for computational tasks
    if _looks_computational(task):
        # Try Python approach up to 2 times
        for attempt in range(1, 3):
            py_answer = _try_python_solve(task, env, attempt)
            if py_answer is not None and py_answer.strip():
                if _verify_answer(task, py_answer, env):
                    return py_answer.strip()
                # If verification fails, try again
                continue
        
        # If Python approach failed, fall back to direct answer
        direct = _direct_answer(task, env)
        if direct:
            return direct
        return ""
    
    # Fall back to direct answer
    return _direct_answer(task, env)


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
        + "\n\nKey improvements to consider:\n"
        "1. ALWAYS use env.python() for any task involving arithmetic, counting, probability, logic puzzles, or word problems. Never trust the small model's direct mental math.\n"
        "2. The small model is bad at mental math but decent at writing short Python programs. Force it to write code that computes the answer.\n"
        "3. For probability/dice tasks, the Python code should enumerate all outcomes or use combinatorics, not guess.\n"
        "4. For word problems with subtraction, make sure the order is correct (e.g., 'how much longer' means bigger time - smaller time).\n"
        "5. For logic puzzles (like 'how many sisters does Linda's brother have'), the Python code should explicitly model the relationships.\n"
        "6. Add retry logic: if the first Python attempt gives a wrong-looking answer, try again with a different prompt.\n"
        "7. Verify answers: check that fractions are reduced, that signs are correct, etc.\n"
        "8. Make the _looks_computational heuristic catch more cases: word problems, logic puzzles, anything with numbers.\n"
        "9. For direct answers (non-computational), preserve exact case and formatting.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
