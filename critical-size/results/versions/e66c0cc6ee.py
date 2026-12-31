
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try any code block
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        parts = [p for p in parts if p.strip()]
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_code_block(reply):
    """Extract Python code from a reply, trying multiple strategies."""
    # Strategy 1: ```python ... ```
    for block in reply.split("```"):
        if block.strip().startswith("python"):
            code = block.strip()[6:].strip()
            if code:
                return code
    
    # Strategy 2: Any code block that looks like Python
    for block in reply.split("```"):
        stripped = block.strip()
        if not stripped:
            continue
        # Skip if it's just a language tag
        if stripped.lower() in ("python", "py", "python3"):
            continue
        # Look for Python-like content
        if any(kw in stripped for kw in ["print(", "import ", "def ", "for ", "while ", "if "]):
            return stripped
    
    # Strategy 3: If the whole reply looks like code
    if any(kw in reply for kw in ["print(", "import ", "def "]):
        return reply.strip()
    
    return None


def _try_python_solve(task, env):
    """Ask the small model to write a Python program that solves the task, run it, return the result."""
    prompt = (
        "Write a short, correct Python program that solves this task and prints ONLY the final answer on one line (no explanation, no extra text, no units).\n"
        "The program must be self-contained, use only the standard library, and handle the math correctly.\n"
        "If the answer is a fraction, reduce it. If it's a number, print just the number.\n"
        "Wrap your entire response in a ```python code block containing only the program.\n\n"
        "TASK:\n" + task + "\n\n"
        "Remember: print exactly one line that is the answer."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = _extract_code_block(reply)
    if code is None:
        return None
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            # Clean up: remove common prefixes/suffixes
            stdout = stdout.strip()
            return stdout
    except Exception:
        pass
    return None


def _try_python_solve_v2(task, env):
    """Alternative prompt for Python solving, with more emphasis on correctness."""
    prompt = (
        "Solve this task by writing Python code. The code should:\n"
        "1. Compute the answer step by step\n"
        "2. Print ONLY the final answer on one line\n"
        "3. For probabilities, return a reduced fraction like 1/6\n"
        "4. For numbers, print just the number (no units, no decimal point if it's an integer)\n\n"
        "TASK:\n" + task + "\n\n"
        "Put your code in a ```python block."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = _extract_code_block(reply)
    if code is None:
        return None
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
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
        "Preserve the exact case of any words.\n"
        "If the answer is a number, print just the number.\n"
        "If the answer is a fraction, write it as a/b in reduced form.\n\n"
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
        "probability of", "expected value", "average",
        "odds of", "chance of", "likelihood",
        "how much", "how far", "how fast", "how high",
        "yards", "miles", "feet", "meters", "kilometers",
        "per minute", "per second", "per hour",
        "longer", "shorter", "faster", "slower",
        "sisters", "brothers", "cousins", "uncles", "aunts",
        "dice", "die", "roll", "rolls",
        "number of", "total of",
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
    if re.search(r'\d+\s*(yards|miles|feet|meters|km|hours|minutes|seconds)', task):
        return True
    return False


def _clean_answer(answer):
    """Clean up the answer: remove units, fix formatting."""
    if not answer:
        return answer
    answer = answer.strip()
    # Remove common unit suffixes
    import re
    answer = re.sub(r'\s*(yards?|miles?|feet|meters?|km|hours?|minutes?|seconds?)\s*$', '', answer, flags=re.IGNORECASE)
    # If it's a float that's an integer, convert to int
    try:
        val = float(answer)
        if val == int(val):
            answer = str(int(val))
    except (ValueError, TypeError):
        pass
    return answer


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    if _looks_computational(task):
        # Try Python approach first
        py_answer = _try_python_solve(task, env)
        if py_answer is not None and py_answer.strip():
            return _clean_answer(py_answer)
        
        # Try a second Python approach
        py_answer2 = _try_python_solve_v2(task, env)
        if py_answer2 is not None and py_answer2.strip():
            return _clean_answer(py_answer2)
    
    # Fall back to direct answer
    direct = _direct_answer(task, env)
    return _clean_answer(direct)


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
        "1. The small model is bad at mental math but good at writing short Python programs. ALWAYS use env.python() for computational tasks.\n"
        "2. For probability/dice problems, the Python code should enumerate all outcomes or use exact fractions (fractions module).\n"
        "3. For word problems involving relatives, the Python code should reason about the family structure explicitly.\n"
        "4. For unit conversion/rate problems, make sure the Python code does the division correctly and the answer is positive.\n"
        "5. For bit-counting, use bin(n).count('1') in Python.\n"
        "6. The _looks_computational heuristic should catch more task types.\n"
        "7. Try multiple Python code generation attempts if the first one fails.\n"
        "8. Clean up answers: remove units, convert floats to ints when appropriate.\n"
        "9. For reduced fractions, use math.gcd.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
