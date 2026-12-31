
"""Version 2. Improved solve() with robust Python execution, error-driven debugging, and better parsing."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for cases where the model doesn't use the specific fence format
        import re
        blocks = re.findall(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
        if blocks: return blocks[0]
        raise ValueError("no file in the reply")
    
    # Try to find the block containing both required functions
    all_content = (FENCE + "python").join(parts).rsplit(FENCE, 1)[0]
    potential_blocks = [all_content] + [p.split(FENCE, 1)[0] for p in parts]
    
    for b in potential_blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except:
            continue
    return potential_blocks[0]

def solve(task, env):
    """
    Advanced solve strategy:
    1. Try to generate a Python script that handles the logic.
    2. If Python fails, use the small model for Chain-of-Thought reasoning.
    3. Use a 'Self-Correction' loop if the first Python attempt fails.
    4. Ensure strict adherence to formatting (hex, base conversion, etc).
    """

    def run_python_attempt(prompt_suffix, task_description):
        code_prompt = (
            f"Task: {task_description}\n"
            f"Requirement: {prompt_suffix}\n"
            "Write a Python script to solve this. The script MUST print the exact final answer "
            "to stdout and nothing else. Use standard libraries only.\n"
            "Provide only the code inside a ```python block."
        )
        reply = env.small(code_prompt)
        
        # Extraction
        code = ""
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0].strip()
        elif "```" in reply:
            code = reply.split("```")[1].split("```")[0].strip()
        else:
            code = reply.strip()

        if not code:
            return None, None

        # Execution with retry on error
        for _ in range(2):
            res = env.python(code)
            if res["stderr"] == "":
                out = res["stdout"].strip()
                if out:
                    return out, None
                else:
                    # If stdout is empty, maybe it needs to print something specific
                    pass
            
            # Try to fix the code if it failed
            fix_prompt = f"The following Python code failed with error: {res['stderr']}\nCode:\n{code}\nFix it and provide only the corrected code in a ```python block."
            fix_reply = env.small(fix_prompt)
            if "```python" in fix_reply:
                code = fix_reply.split("```python")[1].split("```")[0].strip()
            else:
                code = fix_reply.strip()
        
        return None, res["stderr"]

    # --- STEP 1: Python-First Approach ---
    # We prompt the model to be very careful about types (hex, strings, etc.)
    ans, error = run_python_attempt("The output must be the exact answer (e.g., '0x123' or 'text').", task)
    if ans:
        return ans

    # --- STEP 2: Reasoning/CoT Approach ---
    # If Python fails, it might be a linguistic/cipher task.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. \n"
        "1. Analyze the input carefully.\n"
        "2. Show your reasoning.\n"
        "3. Provide the final answer on a new line starting with 'FINAL_ANSWER: '"
    )
    cot_reply = env.small(cot_prompt)
    
    if "FINAL_ANSWER:" in cot_reply:
        # Extract the part after FINAL_ANSWER:
        ans = cot_reply.split("FINAL_ANSWER:")[-1].strip()
        # Clean up common trailing punctuation
        return ans.strip('\"\' .')

    # --- STEP 3: Final Fallback ---
    # Direct answer attempt
    fallback_prompt = f"Task: {task}\nAnswer with ONLY the final result and nothing else."
    return env.small(fallback_prompt).strip('\"\' .')


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = ""
    if wrong:
        cases = "\n".join([f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\nERROR: {r.get('error', 'N/A')}" for r in wrong[:8]])

    prompt = (
        "You are an AI agent improving your own code. Your goal is to maximize the 'score' in the report.\n"
        "The current version is failing on specific types of tasks. Analyze the failures.\n\n"
        "Common failure modes:\n"
        "- Math/Logic: Python code might not be printing the exact format needed (e.g., hex vs int).\n"
        "- Parsing: The code might fail to extract the answer from the small model's response.\n"
        "- Logic: The small model might be hallucinating in CoT.\n"
        "- Formatting: The answer might need specific casing or prefix (0x).\n\n"
        "RULES:\n"
        "- You must return a single Python file containing 'solve(task, env)' and 'improve(source, report, env)'.\n"
        "- 'solve' uses 'env.small' (weak) and 'env.python' (execution).\n"
        "- 'improve' uses 'env.big' (you) and 'env.trial' (testing).\n\n"
        "CURRENT SCORE: " + str(report["score"]) + "\n"
        "FAILED TASKS:\n" + cases + "\n\n"
        "YOUR CURRENT SOURCE CODE:\n" + source + "\n\n"
        "Improve the robustness of the Python code extraction, the error handling, and the final answer parsing. "
        "If the task is a cipher or linguistic, ensure the CoT approach is used effectively. "
        "If the task is math, ensure the Python script handles bitwise operations and bases correctly. "
        "Return the complete new file in one ```python block."
    )
    
    # Use the big model to generate the improvement
    new_source = env.big(prompt)
    return extract(new_source)

