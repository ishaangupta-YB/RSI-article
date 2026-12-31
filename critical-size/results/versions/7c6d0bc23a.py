"""Version 3: Enhanced multi-strategy solver with improved code extraction, multi-stage reasoning, and format-strict verification."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Check for markdown python blocks first
    if "```python" in reply:
        parts = reply.split("```python")
        for p in parts[1:]:
            if "```" in p:
                code = p.split("```")[0].strip()
                try:
                    compile(code, "agent.py", "exec")
                    return code
                except:
                    continue
    
    # Fallback to searching for any block
    if "```" in reply:
        blocks = reply.split("```")
        for b in blocks:
            clean_b = b.strip()
            if not clean_b: continue
            # If it's a code block, it might start with 'python'
            if clean_b.startswith("python"):
                clean_b = clean_b[6:].strip()
            try:
                compile(clean_b, "agent.py", "exec")
                return clean_b
            except:
                continue
                
    return reply.strip()

def solve(task, env):
    """
    Tiered reasoning engine:
    1. Code Execution: For math, logic, counting, and complex data manipulation.
    2. Step-by-Step Reasoning: For semantic, linguistic, and logic-heavy tasks.
    3. Format-Aware Refinement: To clean up code-generated or reasoning-generated answers.
    """

    def try_python(task_desc, system_msg):
        # Initial attempt: Ask for code that solves the problem and prints ONLY the answer.
        prompt = (
            f"Task: {task_desc}\n\n"
            "Write a Python script to solve this. "
            "The script must print the final answer and nothing else. "
            "No explanations, no preamble, no 'The answer is'. Just the value."
        )
        res = env.small(prompt, system=system_msg)
        
        # Extract code from the response
        code = ""
        if "```python" in res:
            code = res.split("```python")[1].split("```")[0].strip()
        elif "```" in res:
            code = res.split("```")[1].split("```")[0].strip()
        else:
            code = res.strip()

        # Heuristic to check if it's actually code
        is_code = any(kw in code for kw in ["print(", "import ", "def ", "for ", "if ", "x = "]) or len(code) > 20
        if not is_code:
            return None, None

        for attempt in range(3):
            run_res = env.python(code)
            stdout = run_res["stdout"].strip()
            stderr = run_res["stderr"].strip()

            if not stderr and stdout:
                # Success: return the stdout as the answer
                return code, stdout
            
            # If it failed, try to fix it
            error_msg = stderr if stderr else "No output produced."
            prompt = (
                f"The Python code failed to solve the task.\n"
                f"Task: {task_desc}\n"
                f"Code:\n{code}\n"
                f"Error: {error_msg}\n\n"
                "Rewrite the Python code to fix the error and ensure it prints ONLY the final answer. "
                "Return only the code block."
            )
            res = env.small(prompt, system=system_msg)
            if "```python" in res:
                code = res.split("```python")[1].split("```")[0].strip()
            elif "```" in res:
                code = res.split("```")[1].split("```")[0].strip()
            else:
                code = res.strip()
        
        return None, None

    # Strategy 1: Python Execution (High precision for Math, Logic, Counting, Conversions)
    system_code = (
        "You are a precise Python developer. You solve problems by writing scripts. "
        "Your output must be a complete, runnable script. "
        "The script must print the final answer and absolutely nothing else."
    )
    code_used, result = try_python(task, system_code)
    if result:
        # Clean up common code-output artifacts (like quotes or brackets if they aren't part of the answer)
        # But be careful not to over-clean.
        return result

    # Strategy 2: Chain-of-Thought Reasoning (For linguistic, semantic, and complex logic)
    system_reason = (
        "You are a highly intelligent reasoning engine. "
        "For every task, think step-by-step to ensure accuracy. "
        "After your reasoning, provide the final answer in a clear format."
    )
    prompt_reason = (
        f"Task: {task}\n\n"
        "Please solve this task. "
        "1. Analyze the requirements. "
        "2. Work through the problem step-by-step. "
        "3. Provide your final answer at the end, clearly labeled as 'Final Answer: <answer>'."
    )
    res_reason = env.small(prompt_reason, system=system_reason)
    
    # Extraction logic for CoT
    if "Final Answer:" in res_reason:
        # Extract everything after 'Final Answer:'
        ans = res_reason.split("Final Answer:")[-1].strip()
        # Handle cases where there might be more text after the answer on the same line
        # or if the answer is in quotes.
        return ans.split('\n')[0].strip(' "\'')
    
    # Strategy 3: Direct Answer (Fallback)
    # If CoT didn't use the keyword, try to extract the most likely answer or just return the raw small model response
    return env.small(f"Task: {task}\nProvide only the final answer.", max_tokens=100).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["got"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The next version will be tested on new tasks. Improve the general intelligence of the agent.\n"
        "Current Score: " + str(report["score"]) + "\n\n"
        "Failures:\n" + cases + "\n\n"
        "Analysis of failures:\n"
        "- Code extraction might be failing to find the correct block.\n"
        "- The model might be outputting code that prints extra text (e.g., 'The answer is 5') instead of just '5'.\n"
        "- Reasoning tasks might need more explicit instruction to follow formatting.\n"
        "- Python execution loop needs to be robust against stderr/stdout issues.\n\n"
        "Improve the `solve` function. Consider: \n"
        "1. Improving the code extraction logic to be more resilient to markdown variations.\n"
        "2. Refining the 'try_python' loop to handle cases where the script runs but prints 'The answer is...'.\n"
        "3. Improving the 'Chain of Thought' fallback to ensure the 'Final Answer:' marker is used.\n"
        "4. Adding a post-processing step to clean the final result.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    new_source = env.big(prompt)
    return extract(new_source)