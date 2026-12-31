
"""Version 2. Improved solve() with a robust Python-driven execution loop and error-correction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for different markdown styles
        import re
        blocks = re.findall(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
        if not blocks: return reply
        blocks = blocks
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
        except: continue
    return blocks[0]


def solve(task, env):
    """
    Improved solve using a loop:
    1. Generate code to solve the task.
    2. Run code.
    3. If output is wrong or error, use the error to refine the code.
    4. If code fails repeatedly, fallback to reasoning.
    """
    
    # Strategy 1: Python-First (Best for Math, Probability, and Logic)
    # We ask for a script that calculates the answer and prints it.
    # We also tell it to handle fractions or specific formats if needed.
    
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer on the last line. "
        "If the answer is a fraction, print it as 'numerator/denominator'. "
        "If it is a decimal, print it as a number. "
        "Use the math or fractions module if necessary. "
        "Ensure the code is complete and runnable. No explanation."
    )

    current_code = env.small(code_prompt)
    if "```python" in current_code:
        current_code = current_code.split("```python")[1].split("```")[0].strip()
    elif "```" in current_code:
        current_code = current_code.split("```")[1].split("```")[0].strip()

    # We have up to 6 python runs. We'll use a loop to refine.
    for attempt in range(4):
        res = env.python(current_code)
        stdout = res["stdout"].strip()
        stderr = res["stderr"].strip()

        if not stderr and stdout:
            # Check if stdout is likely the answer (it might contain extra text)
            # We'll try to extract the last word/number as the answer
            ans = stdout.split('\n')[-1].strip()
            # Basic check: if it's a very long sentence, it's probably not just the answer
            if len(ans.split()) < 10:
                return ans
        
        # If we reach here, the code failed or output was bad. Refine.
        refine_prompt = (
            f"The previous Python code failed or produced the wrong result.\n"
            f"Task: {task}\n"
            f"Code:\n{current_code}\n"
            f"Error/Output:\nSTDOUT: {stdout}\nSTDERR: {stderr}\n\n"
            "Rewrite the code to fix the error and correctly solve the task. "
            "Print ONLY the final answer."
        )
        current_code = env.small(refine_prompt)
        if "```python" in current_code:
            current_code = current_code.split("```python")[1].split("```")[0].strip()
        elif "```" in current_code:
            current_code = current_code.split("```")[1].split("```")[0].strip()

    # Strategy 2: Reasoning Fallback (Best for spelling or if code logic is too hard for small model)
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step by step. "
        "Provide your reasoning, then end your response with 'Final Answer: <answer>' "
        "where <answer> is just the value, number, or string requested."
    )
    
    cot_reply = env.small(cot_prompt)
    if "Final Answer:" in cot_reply:
        return cot_reply.split("Final Answer:")[-1].strip()
    
    return cot_reply.strip()


def improve(source, report, env):
    """Analyze failures and improve the agent's code generation and error handling."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    for r in wrong:
        error_analysis += (
            f"TASK: {r['task']}\n"
            f"EXPECTED: {r['expected']}\n"
            f"GOT: {r['got']}\n"
            f"ERROR: {r.get('error', 'N/A')}\n\n"
        )

    prompt = (
        "You are an expert AI engineer. Improve the following self-improving agent.\n\n"
        "The agent uses a Python-execution loop to solve tasks. "
        "Common failure modes observed:\n"
        "1. Mathematical precision (e.g., probability/fractions).\n"
        "2. Logic errors in code (e.g., binary string swaps).\n"
        "3. Parsing the output of the Python script.\n\n"
        "IMPROVEMENT STRATEGIES:\n"
        "- Make the Python generation prompt more explicit about using `fractions.Fraction` for exactness.\n"
        "- Improve the 'refinement' loop: make the prompt to `env.small` better at debugging.\n"
        "- Add a more robust way to extract the answer from `stdout` (e.g., looking for numbers/fractions).\n"
        "- If the task involves strings/spelling, ensure the fallback CoT is strong.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILED TASKS:\n" + error_analysis + "\n\n"
        "Return the full improved source code in a single ```python block."
    )
    
    return extract(env.big(prompt))
