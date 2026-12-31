
"""Version 3: Advanced multi-strategy solver with improved Python execution and extraction logic."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")
        # The code is between the first ```python and the next ```
        # Or if there is only one ```python, it's until the end.
        content = parts[1].split("```")[0]
        return content.strip()
    elif "```" in reply:
        parts = reply.split("```")
        # Try to find a block that looks like code (contains def)
        for p in parts:
            if "def " in p:
                return p.strip()
        return parts[1].strip()
    return reply.strip()


def solve(task, env):
    """
    Answer one task using a hierarchy of strategies:
    1. Python Execution (Primary for Math/Logic/Counting/Conversion/Coding)
    2. Chain-of-Thought Reasoning (Primary for Linguistic/Relational/Complex Context)
    3. Direct Extraction (Fallback)
    """

    # --- STRATEGY 1: PYTHON EXECUTION ---
    # We use two attempts for Python. Most failures in the logs were:
    # - Math errors (dice/probability) -> Python is better.
    # - Counting errors (animals) -> Python is better.
    # - Logic/Relationship errors -> Python (simulating relationships) is often better.
    # - String manipulation (reverse/cipher) -> Python is better.

    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print the final answer as the very last line of output. "
        "Requirements:\n"
        "- For math/probability: calculate precisely. If a fraction is needed, print it as 'a/b'.\n"
        "- For base conversion: use integer math or int(s, base).\n"
        "- For counting: iterate through lists or use precise arithmetic.\n"
        "- For string tasks: use Pythonic methods.\n"
        "- For relationship tasks: model the entities as objects or dictionaries.\n"
        "- Do not print any explanations, only the final answer on the last line."
    )

    for attempt in range(2):
        script_reply = env.small(python_prompt, temperature=0.0)
        
        # Robust code extraction
        code = ""
        if "```python" in script_reply:
            code = script_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in script_reply:
            code = script_reply.split("```")[1].split("```")[0].strip()
        else:
            # Fallback: check if the whole reply is code or contains code
            code = script_reply.strip()

        if not code or "import" not in code and "print" not in code and "def" not in code:
            # If it doesn't look like code, don't waste an execution attempt
            if attempt == 0: # Only skip if it's the first attempt
                continue
            else:
                break

        try:
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
                    if lines:
                        ans = lines[-1]
                        # If the model printed something like 'The answer is 5', 
                        # we try to extract the last word/number.
                        # But per prompt, it should just be the answer.
                        return ans
        except Exception:
            continue

    # --- STRATEGY 2: REASONING (CoT) ---
    # If Python fails, use the remaining call for reasoning.
    # We explicitly ask for a 'FINAL_ANSWER:' tag.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step by step. "
        "Think carefully about every detail (e.g., counting legs, relationship directions, base conversion rules). "
        "After your reasoning, provide your final answer on a new line "
        "starting with 'FINAL_ANSWER: '. "
        "The final answer should be ONLY the answer itself, formatted exactly as expected (e.g., no 'The answer is...', no extra words)."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "FINAL_ANSWER:" in reasoning_reply:
        ans_part = reasoning_reply.split("FINAL_ANSWER:")[-1].strip()
        # Take only the first line in case the model continues talking
        ans = ans_part.split('\n')[0].strip()
        # Remove common wrapping punctuation
        return ans.strip(' "\'')

    # --- STRATEGY 3: FALLBACK ---
    # Direct request for the answer if all else fails.
    fallback_reply = env.small(f"Task: {task}\nProvide only the final answer.", temperature=0.0)
    return fallback_reply.strip().strip('"').strip("'")


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" 
        for r in wrong
    )
    
    prompt = (
        "You are an expert AI agent developer. You are improving a self-improving agent.\n"
        "The current version has a score of " + str(report["score"]) + ".\n\n"
        "ANALYSIS OF FAILURES:\n" + cases + "\n\n"
        "INSTRUCTIONS:\n"
        "1. Analyze why the current solve() failed. Common reasons:\n"
        "   - Python script generation failed (syntax, logic, or bad extraction).\n"
        "   - The small model's reasoning was incorrect or formatted poorly.\n"
        "   - The answer extraction logic missed the target.\n"
        "   - The small model was asked to do something it couldn't (like math) without Python.\n"
        "2. Improve the `solve` function. Focus on:\n"
        "   - Better code extraction from the small model's response.\n"
        "   - Better handling of different answer types (fractions, hex, strings).\n"
        "   - More robust 'FINAL_ANSWER' extraction.\n"
        "   - Using the 3-call limit more intelligently.\n"
        "3. Ensure `improve` and `extract` remain functional.\n\n"
        "Return the complete code in a single ```python block.\n\n"
        "CURRENT SOURCE:\n" + source
    )
    
    improved_code_raw = env.big(prompt)
    return extract(improved_code_raw)
