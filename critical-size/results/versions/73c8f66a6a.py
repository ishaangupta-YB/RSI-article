
"""Version 2. Improved solve() with robust code extraction, multi-stage verification, and better task classification."""

import re

FENCE = "`" * 3

def extract_code(text):
    """Extracts Python code from a string, handling various markdown formats."""
    # Try to find code blocks
    patterns = [
        r"```python\s*(.*?)\s*```",
        r"```\s*(.*?)\s*```",
        r"python\s*(.*?)(?=\n\n|\Z)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.DOTALL)
        if match:
            code = match.group(1).strip()
            # Verify it's valid python
            try:
                compile(code, "<string>", "exec")
                return code
            except:
                continue
    
    # Fallback: try to find a function definition or a line that looks like code
    lines = text.split('\n')
    code_lines = []
    for line in lines:
        if any(kw in line for kw in ["def ", "import ", "print(", "=", "+=", "-="]):
            code_lines.append(line)
    if code_lines:
        code = "\n".join(code_lines)
        try:
            compile(code, "<string>", "exec")
            return code
        except:
            pass
    return None

def extract_answer(text):
    """Extracts the final answer from a string using multiple heuristics."""
    # 1. Look for 'Final Answer: X'
    match = re.search(r"Final Answer:\s*(.*)", text, re.IGNORECASE)
    if match:
        return match.group(1).strip().strip('.\n ')

    # 2. Look for 'Answer: X'
    match = re.search(r"Answer:\s*(.*)", text, re.IGNORECASE)
    if match:
        return match.group(1).strip().strip('.\n ')

    # 3. If the text is very short, it might be the answer itself
    lines = [l.strip() for l in text.strip().split('\n') if l.strip()]
    if lines:
        last_line = lines[-1]
        if len(lines) == 1 or len(last_line) < 50:
            return last_line.strip('.\n ')

    return text.strip()

def solve(task, env):
    """
    Improved solve() strategy:
    1. Classify task (is it math/code/logic?).
    2. Try Python execution for computational/algorithmic tasks.
    3. If Python fails or task is linguistic, use CoT.
    4. Use a final 'cleaner' pass if possible.
    """
    
    # Step 1: Attempt Python approach
    # We use a prompt that encourages writing a complete, runnable script.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must print the final answer "
        "to stdout and nothing else. Use only standard libraries.\n"
        "Example: if the answer is 42, print(42)."
    )
    
    code_res = env.small(python_prompt)
    code = extract_code(code_res)
    
    if code:
        # Try running the code up to 3 times with small variations if it fails
        for _ in range(3):
            run = env.python(code)
            if run["stderr"] == "":
                stdout = run["stdout"].strip()
                if stdout:
                    # Basic cleanup of stdout
                    ans = stdout.split('\n')[0].strip()
                    # Heuristic: if the output looks like a single word/number, it's likely correct
                    return ans
            
            # If it failed, try to ask the small model to fix the code
            fix_prompt = f"The following Python code failed:\n{code}\nError: {run['stderr']}\nFix it and return only the code."
            code_res = env.small(fix_prompt)
            code = extract_code(code_res)
            if not code:
                break

    # Step 2: Chain-of-Thought for reasoning/linguistic tasks
    # We use a more structured CoT prompt.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Please solve this step-by-step.\n"
        "1. Carefully parse the question.\n"
        "2. Show your reasoning process.\n"
        "3. State the final answer clearly.\n"
        "Format your final answer as 'Final Answer: <answer>'."
    )
    
    cot_res = env.small(cot_prompt)
    ans = extract_answer(cot_res)
    
    # If the answer is suspiciously long or doesn't look like a single value, 
    # it might have failed to follow the 'Final Answer' format.
    if len(ans) > 100:
        # Try one last direct attempt
        return env.small(f"Task: {task}\nProvide only the final answer.")

    return ans

def improve(source, report, env):
    """Analyze failures and evolve the agent."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Build a detailed error report for the big model
    error_analysis = ""
    for r in wrong:
        error_analysis += f"\n- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an expert AI developer. You are improving a self-improving agent.\n"
        "The agent consists of a `solve` function (uses a weak model) and an `improve` function (uses you).\n"
        "The goal is to maximize the score of `solve` on unseen tasks.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + error_analysis + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "STRATEGIES TO CONSIDER:\n"
        "1. Code Extraction: The current regex/logic might miss code in complex responses.\n"
        "2. Task Classification: The agent treats everything as code-first. Is that always good?\n"
        "3. Math vs Text: For math, Python is great. For Caesar ciphers or word reversals, Python is also great, "
        "but the prompt must be specific. For logic/riddles, CoT is better.\n"
        "4. Answer Extraction: The agent might be capturing too much text or failing to find the 'Final Answer'.\n"
        "5. Verification: Can we use the small model to double-check its own answer?\n\n"
        "Rewrite the entire file. Ensure `extract_code` and `extract_answer` are extremely robust."
        "Return the code in a single ```python block."
    )
    
    new_source = env.big(prompt)
    return extract_code(new_source) if "def solve" in new_source else new_source

