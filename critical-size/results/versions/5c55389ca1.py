
"""Version 2. Improved solve() using robust Python execution, error-driven correction, and enhanced reasoning."""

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
    A robust solver that prioritizes Python simulation for math/logic/counting
    and uses a feedback loop to correct code errors.
    """
    
    def run_python_attempt(prompt_template, task_val, iterations=2):
        for i in range(iterations):
            # Refine prompt based on iteration (provide error feedback if i > 0)
            feedback = ""
            if i > 0:
                feedback = f"\nYour previous code failed with error: {last_error}. Please fix it."
            
            prompt = prompt_template.format(task=task_val, feedback=feedback)
            reply = env.small(prompt)
            
            # Extraction
            code = ""
            if "```python" in reply:
                code = reply.split("```python")[1].split("```")[0].strip()
            elif "```" in reply:
                code = reply.split("```")[1].split("```")[0].strip()
            else:
                code = reply.strip()
            
            # Cleanup common LLM mistakes like markdown or text before code
            if "def solve" not in code and "import" not in code:
                # If it's just a snippet, wrap it in a way that we can run it
                # But here we expect the model to provide a script that prints the answer.
                pass

            try:
                result = env.python(code)
                if result["stderr"]:
                    last_error = result["stderr"]
                    continue
                stdout = result["stdout"].strip()
                if stdout:
                    # Return the first line of output
                    return stdout.split('\n')[0]
            except Exception as e:
                last_error = str(e)
                continue
        return None

    # Strategy 1: Python Simulation (Best for math, probability, logic, and complex strings)
    # We ask the model to write a script that models the problem.
    py_prompt = (
        "Write a Python script to solve this task. "
        "For math or probability, use loops or itertools to simulate or calculate exactly. "
        "For logic, model the entities and their relationships. "
        "The script MUST print the final answer and nothing else. "
        "Task: {task}\n"
        "{feedback}\n"
        "Provide the code in a ```python block."
    )
    
    ans = run_python_attempt(py_prompt, task)
    if ans:
        return ans

    # Strategy 2: Chain-of-Thought Reasoning (Best for linguistic or simple pattern tasks)
    cot_prompt = (
        "Task: {task}\n\n"
        "Step-by-step reasoning:\n"
        "1. Analyze the input carefully.\n"
        "2. Perform calculations or logical steps.\n"
        "3. Final Answer: <answer>\n"
        "Provide the final answer clearly at the end."
    )
    
    cot_reply = env.small(cot_prompt.format(task=task))
    if "Final Answer:" in cot_reply:
        # Extract everything after 'Final Answer:' and clean it
        return cot_reply.split("Final Answer:")[-1].strip().strip('\"').strip("'").strip('.')
    
    # Strategy 3: Direct Fallback
    fallback = env.small(f"Task: {task}\nRespond with only the exact answer.")
    return fallback.strip()

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong[:10])
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent.\n"
        "The current agent uses a Python-first approach with a fallback to Chain-of-Thought.\n"
        "The goal is to increase the score by making the solve() function more robust.\n\n"
        "CRITICAL LESSONS FROM FAILURES:\n"
        f"{cases}\n\n"
        "ANALYSIS OF PREVIOUS FAILURES:\n"
        "- If it's a math/probability task (like dice), the code must be exact (e.g., using fractions or exhaustive counting).\n"
        "- If it's a logic/relation task (like friends), the code must model the set of people correctly.\n"
        "- If it's a cipher task, the code should attempt to brute-force or use frequency analysis.\n"
        "- If it's a hex/bit task, ensure integer types and bitwise operators are used correctly.\n\n"
        "INSTRUCTIONS:\n"
        "1. Improve the Python code generation prompt to be more explicit about accuracy.\n"
        "2. Improve the error-handling loop to better utilize the 'env.python' feedback.\n"
        "3. Ensure 'solve' can handle different answer formats (hex, fractions, etc.).\n"
        "4. Keep the 'improve' function and all arguments.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "Return the full improved code in a ```python block."
    )
    
    # Use big model to generate the improvement
    improved_code = env.big(prompt)
    return extract(improved_code)
