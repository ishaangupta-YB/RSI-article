
"""Version 2: Improved solve() with a robust Code Interpreter pattern, verification loop, and specialized prompt engineering."""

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
    """
    Answer one task using a multi-stage approach:
    1. Generate a Python script via env.small.
    2. Execute the script via env.python.
    3. If the output looks like a failure (e.g., too long, nonsense, or code error), 
       retry with a more detailed prompt.
    4. If all code attempts fail, fallback to a direct small model call.
    """

    # Attempt 1: Standard Code Generation
    code_prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script must: \n"
        "1. Perform all necessary calculations or logic.\n"
        "2. Print ONLY the final answer to stdout (no extra text, no explanations).\n"
        "3. Handle edge cases (like hex formatting, base conversions, or probability) using standard Python libraries.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON CODE:"
    )
    
    code_attempt = env.small(code_prompt, temperature=0.0)
    
    # Clean code attempt
    if "```python" in code_attempt:
        code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
    elif "```" in code_attempt:
        code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
    code_attempt = code_attempt.strip()

    # Try to execute the code
    try:
        result = env.python(code_attempt)
        if result["stderr"] == "" and result["stdout"].strip():
            ans = result["stdout"].strip()
            # Heuristic: If the answer is extremely long and looks like repeated garbage 
            # (often seen in base conversion failures), it's likely wrong.
            if len(ans) < 500:
                return ans
    except Exception:
        pass

    # Attempt 2: Refined Code Generation (if Attempt 1 failed or gave suspicious output)
    # We provide more context to the small model to avoid common pitfalls.
    refined_prompt = (
        "The previous attempt to solve this via code failed or was incorrect. "
        "Please write a new, more robust Python script. "
        "Be very careful with logic, math, and formatting. "
        "If the task involves math, use float or Decimal for precision. "
        "If it involves base conversion, use int(val, base). "
        "If it involves hex, ensure the format matches the expected output exactly. "
        "Print ONLY the final answer.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON CODE:"
    )
    
    code_attempt = env.small(refined_prompt, temperature=0.0)
    if "```python" in code_attempt:
        code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
    elif "```" in code_attempt:
        code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
    code_attempt = code_attempt.strip()

    try:
        result = env.python(code_attempt)
        if result["stderr"] == "" and result["stdout"].strip():
            ans = result["stdout"].strip()
            if len(ans) < 500:
                return ans
    except Exception:
        pass

    # Final Fallback: Direct answer
    # We ask the small model to be extremely concise.
    fallback_prompt = (
        "Solve the following task. Provide ONLY the final answer. "
        "Do not include any explanations, preamble, or extra text.\n\n"
        "TASK: " + task + "\n\n"
        "FINAL ANSWER:"
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to improve the 'solve' function. "
        "The previous version failed on several types of tasks:\n"
        "1. Logic/Relationship tasks (e.g., 'James to David').\n"
        "2. Math/Probability (e.g., dice rolls, coin flips).\n"
        "3. Base conversions (e.g., base-15 to base-6).\n"
        "4. String manipulation/Ciphers/Reversing.\n"
        "5. Complex logic (e.g., binary swaps, bitwise operations).\n\n"
        "The 'small' model is generating code that sometimes produces garbage or incorrect logic. "
        "The 'solve' function needs to be more resilient by: \n"
        "- Improving the prompts sent to 'env.small' to ensure higher quality code.\n"
        "- Implementing a multi-attempt strategy with different prompting styles.\n"
        "- Adding better heuristics to detect if the code's stdout is actually a valid answer.\n"
        "- Handling specific formatting requirements (like hex or fractions) more explicitly in the code generation prompt.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
