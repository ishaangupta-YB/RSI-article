
"""Version 2: Improved solve() with multi-strategy reasoning, code-first approach, and fallback verification."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # If no python block, try to find any block or return whole thing
        if FENCE in reply:
            blocks = reply.split(FENCE)
            for b in blocks:
                try:
                    compile(b.strip(), "agent.py", "exec")
                    if "def solve" in b and "def improve" in b: return b.strip()
                except: continue
        return reply.strip()
    
    # Try to extract the code block
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b.strip(), "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b.strip()
        except: continue
    return blocks[0].strip()

def solve(task, env):
    """
    Improved solve() using a tiered strategy:
    1. Code-First: Attempt to write a Python script to compute the answer.
    2. Verification: If code runs, check if the output is plausible or use it.
    3. Direct Reasoning: If code fails, ask the small model to think step-by-step.
    4. Final Fallback: Direct answer.
    """

    def try_python(task_desc, system_msg):
        prompt = f"Task: {task_desc}\n\nWrite a Python script to find the answer. Print only the result. Use standard libraries."
        res = env.small(prompt, system=system_msg)
        
        code = ""
        if "```python" in res:
            code = res.split("```python")[1].split("```")[0].strip()
        elif "```" in res:
            code = res.split("```")[1].split("```")[0].strip()
        else:
            code = res.strip()

        # If it's not code, it might be a direct answer
        if "def " not in code and "import " not in code and len(code) < 300:
            return None, code

        for attempt in range(3):
            run_res = env.python(code)
            if run_res["stderr"] == "" and run_res["stdout"].strip():
                return code, run_res["stdout"].strip()
            
            # Refinement loop
            error_msg = run_res["stderr"] if run_res["stderr"] else "No output produced."
            prompt = (
                f"The previous Python code failed to solve the task.\n"
                f"Task: {task_desc}\n"
                f"Code:\n{code}\n"
                f"Error: {error_msg}\n\n"
                "Rewrite the code to fix the error and solve the task. Return only the code block."
            )
            res = env.small(prompt, system=system_msg)
            if "```python" in res:
                code = res.split("```python")[1].split("```")[0].strip()
            else:
                code = res.strip()
        return None, None

    # Strategy 1: Python Execution (Best for Math, Logic, Counting, Conversions)
    system_code = (
        "You are an expert Python programmer. Solve the task by writing a script. "
        "The script must print the final answer and nothing else. "
        "Handle edge cases and use precise calculations."
    )
    code_used, result = try_python(task, system_code)
    if result:
        # Small heuristic: if result is a long string of numbers, it might be a mistake in a math task
        # But usually, if the code ran without error, the stdout is our best bet.
        return result

    # Strategy 2: Reasoning / Step-by-Step (Best for Riddles, Spelling, Relationships)
    # If code failed, the task might be linguistic or require reasoning the small model can't code easily.
    system_reason = (
        "You are a logical reasoning assistant. Solve the task step-by-step. "
        "Finally, provide the answer clearly. If the task asks for a specific format, follow it strictly."
    )
    prompt_reason = (
        f"Task: {task}\n\n"
        "Think carefully. If it's a math problem, solve it step-by-step. "
        "If it's a spelling/reversal problem, do it carefully. "
        "Provide your final answer at the very end, preceded by 'Final Answer: '."
    )
    res_reason = env.small(prompt_reason, system=system_reason)
    
    if "Final Answer:" in res_reason:
        return res_reason.split("Final Answer:")[-1].strip()

    # Strategy 3: Direct (Last resort)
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
        "- Math/Logic: The small model might be hallucinating numbers or failing logic.\n"
        "- String manipulation: Small models struggle with reversals or counting characters.\n"
        "- Code generation: The code might be failing or the small model isn't outputting valid code.\n"
        "- Context: Some tasks require deep semantic understanding (e.g., family relationships).\n\n"
        "Improve the `solve` function. Consider: \n"
        "1. Better code extraction logic.\n"
        "2. A more robust 'try_python' loop.\n"
        "3. A fallback to a 'Chain of Thought' prompt if code fails.\n"
        "4. More specific system prompts for different task types.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improvement
    new_source = env.big(prompt)
    return extract(new_source)
