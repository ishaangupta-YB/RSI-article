
"""Version 2. Improved solve() with a multi-stage reasoning loop and robust Python execution."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback: try to find any block if the specific pattern fails
        import re
        blocks = re.findall(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
        if blocks: return blocks[0]
        raise ValueError("no file in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            return b
        except (SyntaxError, ValueError): 
            continue
    return blocks[0]

def solve(task, env):
    """
    Answer one task using a multi-stage approach:
    1. Attempt to solve via Python script generation (best for math/logic).
    2. If that fails, use a 'Chain of Thought' prompt with the small model.
    3. If still failing, use a direct answer attempt.
    """
    
    # STAGE 1: Python-heavy approach
    # We ask the model to be extremely careful and include the logic in a script.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must: \n"
        "1. Perform all necessary calculations, logic, or string manipulations.\n"
        "2. Print ONLY the final answer to stdout.\n"
        "3. Handle edge cases (like bitwise operations, probability, or counting).\n"
        "4. Use only the standard library.\n"
        "Do not include any explanations, comments, or markdown outside the code block."
    )
    
    code_reply = env.small(python_prompt, temperature=0.0)
    
    # Robust extraction of code
    code = ""
    if "```python" in code_reply:
        code = code_reply.split("```python")[1].split("```")[0].strip()
    elif "```" in code_reply:
        code = code_reply.split("```")[1].split("```")[0].strip()
    else:
        code = code_reply.strip()

    if code:
        # Try to run the code up to 3 times if it fails (to allow for self-correction if we were in a loop, 
        # but here we just try once and fallback)
        try:
            result = env.python(code)
            if result["stderr"] == "":
                ans = result["stdout"].strip()
                if ans:
                    # Basic cleanup of common LLM artifacts in stdout
                    ans = ans.split('\n')[0].strip().strip('"').strip("'")
                    return ans
        except Exception:
            pass

    # STAGE 2: Chain of Thought (CoT) fallback
    # If Python fails, the task might be linguistic or require reasoning the small model can do better via text.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve the task step-by-step. After your reasoning, provide the final answer "
        "on a new line starting with 'Final Answer: '."
    )
    cot_reply = env.small(cot_prompt, temperature=0.0)
    
    if "Final Answer:" in cot_reply:
        ans = cot_reply.split("Final Answer:")[-1].strip()
        return ans.split('\n')[0].strip().strip('"').strip("'")

    # STAGE 3: Direct fallback
    # Just ask for the answer directly.
    direct_prompt = f"{task}\n\nReply with ONLY the final answer."
    return env.small(direct_prompt, temperature=0.0).strip()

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
        + "\n\nCRITICAL ANALYSIS:\n"
        "1. Math/Bitwise: The small model failed on bitwise and probability. Python is better, but the code generation might be failing or the prompt is weak.\n"
        "2. Logic/Counting: The agent missed counting legs and relationships. This requires better reasoning or more structured Python code.\n"
        "3. String/Cipher: The agent failed to decrypt or reverse strings. This suggests the Python script wasn't robust enough to handle these specific tasks.\n"
        "4. Formatting: The agent sometimes returns the prompt or extra text instead of the answer.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Improve the Python prompt to be more explicit about handling complex logic (like bitwise or probability).\n"
        "- Improve the 'Final Answer' extraction logic in solve().\n"
        "- Ensure the fallback (Stage 2) is very robust.\n"
        "- Consider adding a loop in solve() where if the Python code fails, we try to ask the small model to fix the code (though we are limited by 3 calls).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
