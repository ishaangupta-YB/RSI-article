 blocks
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
            "- If the task asks to reverse a word, list, or string, handle it carefully.\n"
            "- If the task involves a Caesar cipher, determine the shift from the context or try all shifts.\n"
            "- If the task is a word problem, set up the equations carefully.\n"
            "Wrap your entire response in a ```python code block containing only the program.\n\n"
            "TASK:\n" + task + "\n\n"
            "Write the Python program now:"
        )
    else:
        prompt = (
            "Solve this task by writing a Python program. The program must print ONLY the final answer.\n"
            "Think carefully about the logic. Do not guess.\n"
            "Use only the standard library. Print exactly one line.\n"
            "For fractions, reduce them. For numbers, no units.\n"
            "If reversing text, be careful with case and punctuation.\n"
            "If it's a cipher, try to deduce the shift.\n\n"
            "TASK:\n" + task + "\n\n"
            "```python\n"
            "# Your code here\n"
            "