
"""Version 2. Improved solve() with a self-correction loop, better extraction, and a more robust reasoning strategy."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        # Try to find the block that contains both required functions
        blocks = []
        # Case 1: The whole rest of the string is the block
        blocks.append(reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0])
        # Case 2: Individual blocks
        for p in parts:
            blocks.append(p.split(FENCE, 1)[0])
            
        for b in blocks:
            b_clean = b.strip()
            try:
                compile(b_clean, "agent.py", "exec")
                if "def solve" in b_clean and "def improve" in b_clean:
                    return b_clean
            except:
                continue
        return blocks[0]
    return reply

def solve(task, env):
    """
    Improved solve() using a multi-stage approach:
    1. Generate a Python script to solve the task.
    2. If execution fails or output is suspicious, refine the prompt and retry.
    3. If coding fails, use the small model for a direct answer.
    """
    
    def run_script(code_prompt):
        # Attempt to get code from the small model
        script_reply = env.small(code_prompt, temperature=0.0)
        
        # Extract code
        code = ""
        if "```python" in script_reply:
            code = script_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in script_reply:
            code = script_reply.split("```")[1].split("```")[0].strip()
        else:
            code = script_reply.strip()
            
        if not code:
            return None, None

        # Execute code
        try:
            res = env.python(code)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Pure Python approach
    # We ask the model to think step-by-step in comments and print only the result.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "Include comments explaining your logic. "
        "The script must print ONLY the final answer as the very last thing. "
        "If the answer is a fraction, print it as 'a/b'. If it is a hex value, include the '0x'. "
        "Use only the Python standard library."
    )
    
    answer, error = run_script(python_prompt)
    
    # Stage 2: If script failed, try to fix the script by showing the error
    if answer is None and error:
        fix_prompt = (
            f"The previous Python script failed with error: {error}\n"
            f"Task: {task}\n"
            "Please rewrite the Python script to fix the error and solve the task correctly. "
            "Print ONLY the final answer."
        )
        answer, error = run_script(fix_prompt)

    if answer:
        return answer

    # Stage 3: Direct answer if coding fails (for non-computational tasks like logic/riddles)
    # We try to prompt the small model to be more careful.
    direct_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No explanation, no preamble."
    )
    answer = env.small(direct_prompt, temperature=0.0).strip()
    
    # Final attempt: if the answer is a long sentence, try to extract the core part
    # (This is a heuristic for tasks where the model might still chatter)
    if len(answer) > 50:
        # Try to see if there's a specific short answer hidden at the end
        fallback_prompt = f"Task: {task}\nAnswer with only the specific value or word required."
        answer = env.small(fallback_prompt, temperature=0.0).strip()

    return answer

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving an autonomous agent. "
        "The agent's `solve()` function is failing on various tasks (math, logic, string manipulation, etc.).\n\n"
        "Current Score: " + str(report["score"]) + "\n"
        "Failed Tasks:\n" + cases + "\n\n"
        "Improvement Goals:\n"
        "1. Robustness: The `extract` function must be very good at finding Python code in model responses.\n"
        "2. Reasoning: The `solve` function should try to use Python for ANY task that involves numbers, "
        "logic, or transformations. If the first script fails, it should use the error message to self-correct.\n"
        "3. Accuracy: For math, ensure it uses integer math or exact fractions where possible. For logic, "
        "encourage the model to write code that simulates the scenario.\n"
        "4. Fallback: If Python fails, the fallback to `env.small` should be as clean as possible.\n\n"
        "Rules:\n"
        "- Keep `solve(task, env)` and `improve(source, report, env)` signatures.\n"
        "- Use only standard library.\n"
        "- Return the entire file in a single ```python block.\n\n"
        "CURRENT SOURCE:\n" + source
    )
    
    # Use the big model to generate the improvement
    improved_code = env.big(prompt)
    return extract(improved_code)
