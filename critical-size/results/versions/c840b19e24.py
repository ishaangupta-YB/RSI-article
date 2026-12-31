
"""Version 2. Improved solve() with robust code execution, multi-strategy dispatch, and better extraction."""

FENCE = "`" * 3

def extract_code(text):
    """Extracts Python code from a string, looking for markdown blocks."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    elif "```" in text:
        # Try to find a block that looks like code
        blocks = text.split("```")
        for b in blocks:
            if "import" in b or "print(" in b or "def " in b or "=" in b:
                return b.strip()
    # Fallback: if no blocks, check if the text itself is a script
    return text.strip()

def extract_answer(text):
    """Extracts the final answer from text, looking for 'Final Answer:' or the last line."""
    text = text.strip()
    if "Final Answer:" in text:
        return text.split("Final Answer:")[-1].strip().strip('.\n ')
    
    # If there's a lot of text, the answer is likely at the end
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    if lines:
        # Try to find the last line that isn't a code block or a sentence fragment
        return lines[-1].strip('.\n ')
    return text

def solve(task, env):
    """
    Improved solve() strategy:
    1. Identify task type (Math/Logic/Code vs Linguistic).
    2. For Math/Logic/Code: Use Python execution as the primary driver.
    3. For Linguistic/Riddle: Use Chain-of-Thought.
    4. Use a 'Verification' loop: if code output is suspect, try a different prompt.
    """

    # Step 1: Quick classification (heuristic)
    # We use a small call to see if it's a math/logic/coding problem.
    classifier_prompt = f"Is the following task primarily a math, programming, or logic problem? Reply with 'YES' or 'NO'.\nTask: {task}"
    is_math_logic = env.small(classifier_prompt).strip().upper() == "YES"

    if is_math_logic:
        # Strategy: Python Scripting
        # We try to get the model to write a script that calculates the answer.
        code_prompt = (
            f"Task: {task}\n\n"
            "Write a Python script to solve this. The script MUST print only the final answer to stdout. "
            "Include all necessary logic and data. Use the standard library only."
        )
        
        for attempt in range(2):  # Try up to 2 code attempts
            res = env.small(code_prompt)
            code = extract_code(res)
            
            # Clean up common LLM mistakes in code blocks
            if "```" in code:
                code = code.split("```")[0]
            
            run = env.python(code)
            if run["stderr"] == "" and run["stdout"].strip():
                ans = run["stdout"].strip().split('\n')[0]
                # Check if stdout looks like a failed attempt (e.g., an error message or empty)
                if len(ans) < 100:
                    return ans
            
            # If code failed, refine the prompt for the next attempt
            code_prompt = (
                f"The previous code failed. Here was the task: {task}\n"
                "Please write a corrected Python script. Ensure all variables are defined and it prints the exact result."
            )

        # If code fails, fallback to CoT
        cot_prompt = (
            f"Task: {task}\n\n"
            "Solve this step-by-step. Show your reasoning, then provide the final answer "
            "on the very last line, preceded by 'Final Answer: '."
        )
        cot_res = env.small(cot_prompt)
        return extract_answer(cot_res)

    else:
        # Strategy: Linguistic/Reasoning CoT
        cot_prompt = (
            f"Task: {task}\n\n"
            "Carefully read the task and provide a step-by-step reasoning. "
            "Finally, provide the answer on the last line preceded by 'Final Answer: '."
        )
        res = env.small(cot_prompt)
        
        # If it didn't follow the format, try a direct approach
        if "Final Answer:" not in res:
            res = env.small(f"Task: {task}\nProvide only the final answer.")
            
        return extract_answer(res)

def improve(source, report, env):
    """Writes a better version of the agent."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the 'solve' function. Focus on:\n"
        "1. Robustness of code extraction (the current one is fragile).\n"
        "2. Better handling of math/logic vs linguistic tasks.\n"
        "3. Better extraction of the final answer from the small model's text.\n"
        "4. Handling edge cases like hex values, fractions, or specific string formats.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improvement
    new_source = env.big(prompt)
    return extract_code(new_source)
