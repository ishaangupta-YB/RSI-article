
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


def _run_python(task, env, prompt, max_tokens=350):
    """Ask the small model to write a Python program, run it, return the result."""
    reply = env.small(prompt, temperature=0.0, max_tokens=max_tokens)
    code = _extract_code(reply)
    if code is None:
        return None
    # Clean up: remove any trailing comments or extra text
    lines = code.split('\n')
    cleaned_lines = []
    for line in lines:
        if cleaned_lines and line.strip().startswith('#'):
            continue
        cleaned_lines.append(line)
    code = '\n'.join(cleaned_lines).strip()
    if not code:
        return None
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return stdout
    except Exception:
        pass
    return None


def _is_computational(task):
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
        "more money", "less money", "how much", "total",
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


def _is_word_manipulation(task):
    """Check if the task is a simple word/string manipulation."""
    t = task.lower()
    word_ops = [
        "spell this word backward", "reverse this list", "reverse the words",
        "reverse this", "backwards", "reverse the order",
        "decrypt", "caesar cipher", "cipher",
        "comma-separated", "rearrange", "swap the words",
    ]
    for op in word_ops:
        if op in t:
            return True
    return False


def _solve_word_manipulation(task, env):
    """Solve word manipulation tasks by writing Python code."""
    prompt = (
        "Write a short Python program that solves this task exactly and prints ONLY the final answer.\n"
        "Rules:\n"
        "- Use only the standard library.\n"
        "- The program must compute the answer, not guess or hardcode it.\n"
        "- Print exactly one line that is the answer, with no extra text, labels, or punctuation.\n"
        "- For word reversal, reverse the exact characters.\n"
        "- For list reversal, reverse the order of items, preserving exact case and punctuation.\n"
        "- For cipher decryption, apply the correct shift.\n"
        "Wrap your entire response in a ```python code block containing only the program.\n\n"
        "TASK:\n" + task + "\n\n"
        "Write the Python program now:"
    )
    answer = _run_python(task, env, prompt, max_tokens=350)
    if answer and answer.strip():
        return answer.strip()
    # Fallback: ask for direct answer
    prompt2 = (
        "Solve this task. Reply with ONLY the final answer, nothing else.\n"
        "Do not add explanations, labels, or extra punctuation.\n"
        "Preserve the exact case and formatting of the answer.\n\n"
        "TASK:\n" + task
    )
    return env.small(prompt2, temperature=0.0, max_tokens=200).strip()


def _solve_computational(task, env):
    """Solve computational tasks by writing Python code."""
    prompt = (
        "Write a short, correct Python program that solves this task exactly and prints ONLY the final answer.\n"
        "Rules:\n"
        "- Use only the standard library.\n"
        "- The program must compute the answer, not guess or hardcode it.\n"
        "- Print exactly one line that is the answer, with no extra text, labels, or punctuation.\n"
        "- For probabilities, return a reduced fraction like '1/60'.\n"
        "- For numbers, return just the number, no units.\n"
        "- Be careful with the order of operations and subtraction.\n"
        "- For 'how much more' questions, compute (option A cost) - (option B cost) where the answer should be positive if A is better.\n"
        "Wrap your entire response in a ```python code block containing only the program.\n\n"
        "TASK:\n" + task + "\n\n"
        "Write the Python program now:"
    )
    answer = _run_python(task, env, prompt, max_tokens=350)
    if answer and answer.strip():
        return answer.strip()
    # Fallback: ask for direct answer
    prompt2 = (
        "Answer this task. Reply with ONLY the final answer, nothing else.\n"
        "Do not add explanations, labels, or punctuation unless part of the answer.\n"
        "For numbers, no units.\n\n"
        "TASK:\n" + task
    )
    return env.small(prompt2, temperature=0.0, max_tokens=100).strip()


def _direct_answer(task, env):
    """Ask the small model for a direct answer with careful formatting instructions."""
    prompt = (
        "Answer this task. Reply with ONLY the final answer, nothing else.\n"
        "Do not add explanations, labels, or punctuation unless part of the answer.\n"
        "Preserve the exact case of any words.\n\n"
        "TASK:\n" + task
    )
    return env.small(prompt, temperature=0.0, max_tokens=200).strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Check for word manipulation tasks first
    if _is_word_manipulation(task):
        return _solve_word_manipulation(task, env)
    
    # Check for computational tasks
    if _is_computational(task):
        return _solve_computational(task, env)
    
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
        "1. ALWAYS use env.python() for any task involving arithmetic, counting, probability, logic puzzles, word problems, or string manipulation. Never trust the small model's direct mental math or string operations.\n"
        "2. The small model is bad at mental math and string manipulation but decent at writing short Python programs. Force it to write code that computes the answer.\n"
        "3. For probability/dice tasks, the Python code should enumerate all outcomes or use combinatorics, not guess.\n"
        "4. For word problems with subtraction, make sure the order is correct (e.g., 'how much more' means the difference in the right direction).\n"
        "5. For logic puzzles, the Python code should explicitly model the relationships.\n"
        "6. For string/word manipulation (reverse, decrypt, rearrange), always use Python code - the small model is unreliable at these.\n"
        "7. Add retry logic: if the first Python attempt gives a wrong-looking answer, try again with a different prompt.\n"
        "8. Verify answers: check that fractions are reduced, that signs are correct, etc.\n"
        "9. Make the heuristics catch more cases: word problems, logic puzzles, string manipulation, anything with numbers or specific operations.\n"
        "10. For direct answers (non-computational, non-string), preserve exact case and formatting.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
