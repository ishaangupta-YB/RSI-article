
"""Version 3. Enhanced solve() with hybrid reasoning, rigorous math verification, and multi-modal fallback."""

FENCE = "`" * 3

def extract_code(text):
    """Extracts Python code from a string, prioritizing the most likely code block."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    elif "```" in text:
        return text.split("```")[1].split("```")[0].strip()
    return text.strip()

def solve(task, env):
    """
    Improved solve() using a tiered strategy:
    1. Python-First (for Math/Logic/Probability): Write a script to compute the answer.
    2. Python-Verification (for Text/Logic): Use Python to simulate or manipulate strings/logic.
    3. Multi-Step Chain-of-Thought (Fallback): Use the small model for linguistic/reasoning tasks.
    4. Post-processing: Clean up outputs to match expected formats.
    """

    # STRATEGY 1: Python-Centric (The most reliable for math and complex logic)
    # We instruct the model to be extremely precise and use print() for the final result.
    python_prompt = (
        "Solve this task by writing a Python script. "
        "If it involves math, probability, or data, use Python to calculate it exactly. "
        "If it involves string manipulation (like ciphers), write a script to perform it. "
        "The script must print ONLY the final answer to stdout. "
        "Do not print explanations, just the result.\n\n"
        "TASK: " + task + "\n\n"
        "Python script:"
    )
    
    code = extract_code(env.small(python_prompt, temperature=0.0))
    
    # Try up to 4 times to get the Python code right
    for attempt in range(4):
        try:
            res = env.python(code)
            if res["stderr"] == "":
                # Clean up output: strip whitespace and common trailing punctuation
                ans = res["stdout"].strip().strip('.\n ')
                if ans:
                    return ans
            
            # If failed, refine the code
            error_msg = res["stderr"] if res["stderr"] else "The script ran but produced no output. Ensure you use print()."
            refine_prompt = (
                f"The Python code failed for the task: {task}\n"
                f"CODE:\n{code}\n"
                f"ERROR:\n{error_msg}\n"
                "Please fix the code. Ensure the final answer is printed via print(). "
                "Provide ONLY the corrected Python code block."
            )
            code = extract_code(env.small(refine_prompt, temperature=0.0))
        except Exception as e:
            error_msg = str(e)
            refine_prompt = f"Error running code: {error_msg}. Fix the code: {code}"
            code = extract_code(env.small(refine_prompt, temperature=0.0))

    # STRATEGY 2: Linguistic/Relational Fallback (Chain of Thought)
    # If Python fails (common for simple relationship questions or when the model fails to code),
    # we use a more structured prompt for the small model.
    fallback_prompt = (
        "Task: " + task + "\n\n"
        "Instructions:\n"
        "1. Analyze the question carefully.\n"
        "2. Think step-by-step about the relationship, calculation, or logic.\n"
        "3. Provide the final answer as the very last line of your response.\n"
        "4. The final answer should be concise (e.g., a single word, a number, or a short phrase).\n\n"
        "Response:"
    )
    
    # We use a slightly higher temperature to allow for reasoning paths
    fallback_res = env.small(fallback_prompt, temperature=0.4)
    
    # Post-process fallback: Try to find the last non-empty line that looks like an answer
    lines = [l.strip() for l in fallback_res.split('\n') if l.strip()]
    if lines:
        # If the last line is just a period or very short, try the one before it
        candidate = lines[-1].strip(' .')
        if not candidate and len(lines) > 1:
            candidate = lines[-2].strip(' .')
        if candidate:
            return candidate

    return fallback_res.strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\nDetailed Error Analysis:\n"
        for r in wrong:
            error_analysis += (
                f"TASK: {r['task']}\n"
                f"EXPECTED: {r['expected']}\n"
                f"GOT: {r['got']}\n"
                f"ERROR: {r.get('error', 'None')}\n"
                "-------------------\n"
            )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The goal is to maximize the score on a set of diverse tasks (math, logic, relationships, ciphers).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + 
        error_analysis +
        "\n\nOBSERVATIONS FROM RECENT FAILURES:\n"
        "- Math/Probability: The model likely calculated incorrectly or used the wrong formula in Python.\n"
        "- Relationships: The model returned nothing or failed to identify the link (e.g., 'son').\n"
        "- Ciphers: The model failed to write a decoding script or the fallback was too messy.\n"
        "- Empty Output: Many failures resulted in empty 'GOT' strings, suggesting the Python script didn't print or the extraction failed.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Improve code extraction: Use more robust splitting.\n"
        "2. Improve Python utility: Ensure the prompt explicitly demands `print()` and handles math/logic/strings.\n"
        "3. Improve Fallback: If Python fails, use a Chain-of-Thought prompt that forces the answer to the end.\n"
        "4. Clean up the output: Implement better stripping of punctuation and whitespace.\n"
        "5. Robustness: Ensure the `solve` function doesn't crash and always returns something.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract_code(env.big(prompt))
