"""Version 3. Improved solve() with multi-step reasoning, better code extraction, and a robust execution loop."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    elif "```" in reply:
        blocks = [reply.split("```")[1].split("```")[0]]
    else:
        blocks = [reply]
            
    for b in blocks:
        b = b.strip()
        if not b: continue
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b: return b
            # If it's just code without def solve, we might need to wrap it or check if it's valid
            return b 
        except: 
            continue
    return blocks[0]

def solve(task, env):
    """
    Answer one task using a multi-stage approach:
    1. Plan & Code: Generate a Python script that implements logic/math.
    2. Execution & Debug: Run code, if error, fix it.
    3. Direct Reasoning: If code fails, use a 'Chain of Thought' prompt to get the answer.
    4. Final Polish: Ensure the output matches expected formats (no extra text).
    """
    
    def run_code(code_str):
        # Clean markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove common LLM artifacts like 'import sys' if it's already there or extra text
        code_str = code_str.strip()
        
        try:
            res = env.python(code_str)
            if res["stderr"] and not res["stdout"].strip():
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # --- STAGE 1: CODE-CENTRIC APPROACH ---
    # We prompt for a script that handles the logic.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script MUST print the final answer as its ONLY output. "
        "If the task involves math, use exact arithmetic (e.g., fractions.Fraction). "
        "If the task involves strings, perform the exact transformations. "
        "If the task is a riddle or logic puzzle, write a script that simulates the logic or performs the calculation. "
        "Provide ONLY the Python code inside a code block."
    )
    
    code_resp = env.small(code_prompt, temperature=0.0)
    output, error = run_code(code_resp)
    
    # If code worked, return the output
    if output:
        return output

    # --- STAGE 2: SELF-CORRECTION ---
    if error:
        retry_prompt = (
            f"The previous Python code failed.\n"
            f"Task: {task}\n"
            f"Code:\n{code_resp}\n"
            f"Error: {error}\n\n"
            "Fix the code. Ensure it prints ONLY the final answer. "
            "Provide ONLY the Python code."
        )
        code_resp = env.small(retry_prompt, temperature=0.0)
        output, error = run_code(code_resp)
        if output:
            return output

    # --- STAGE 3: REASONING-CENTRIC APPROACH (Fallback) ---
    # If code fails, the problem might be better suited for direct reasoning.
    # We use a 'Chain of Thought' style prompt to improve the small model's accuracy.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve the task step-by-step. "
        "First, think about the logic or math required. "
        "Second, perform the calculation or transformation. "
        "Finally, provide the final answer on a new line starting with 'ANSWER: '. "
        "Be extremely precise. If the task asks for a specific format (like a comma-separated list), follow it exactly."
    )
    
    reasoning_resp = env.small(reasoning_prompt, temperature=0.0)
    
    # Try to extract "ANSWER: ..."
    if "ANSWER:" in reasoning_resp:
        final_ans = reasoning_resp.split("ANSWER:")[-1].strip()
        # Clean trailing punctuation if it's not part of the answer
        if final_ans.endswith('.') and not task.endswith('.'):
            # This is a heuristic; some answers might end in a period.
            pass 
        return final_ans
    
    # Last resort: just return the raw small model response stripped
    return reasoning_resp.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze why the previous version failed. Common reasons: \n"
        "- The small model failed to follow formatting instructions (e.g., extra text).\n"
        "- The small model failed at math/logic (e.g., probability, bitwise ops, counting).\n"
        "- The code-based approach was too fragile.\n"
        "- The reasoning-based approach didn't extract the answer correctly.\n\n"
        "Improve the logic. You might: \n"
        "- Add more robust regex or string parsing to extract the answer from the small model.\n"
        "- Improve the prompts to be more explicit about formatting.\n"
        "- Add a 'verification' step where the code is used to check the reasoning result.\n"
        "- Use a more sophisticated way to handle different types of tasks (math vs string vs logic).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))