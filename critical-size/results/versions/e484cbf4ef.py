
"""Version 2. Improved solve() with a multi-stage reasoning loop: 
1. Generate a Python script for complex tasks.
2. Use a 'Self-Correction' loop where if the script fails, we feed the error back to the small model.
3. Implement a 'Chain of Thought' prompt for the small model to encourage better logic before coding.
4. Improved error handling and fallback mechanisms."""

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
    Improved solve() using a three-step approach:
    1. Attempt to solve via a Python script with a 'Plan-Code-Execute' prompt.
    2. If execution fails, use the error message to ask for a fix.
    3. If coding fails, attempt a direct reasoning-based answer.
    """
    
    def try_python_approach(prompt_text):
        # Attempt to get code
        resp = env.small(prompt_text, temperature=0.0)
        code = ""
        if "```python" in resp:
            code = resp.split("```python")[1].split("```")[0].strip()
        elif "```" in resp:
            code = resp.split("```")[1].split("```")[0].strip()
        else:
            code = resp.strip()
        
        if not code:
            return None, None

        # Run the code
        result = env.python(code)
        return result, code

    # Strategy 1: Python-heavy approach for math/logic/counting
    # We provide a prompt that encourages the model to think step-by-step in comments
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. \n"
        "1. Define all variables clearly.\n"
        "2. Perform calculations step-by-step.\n"
        "3. Print ONLY the final answer as the very last line of output.\n"
        "Use only the standard library."
    )

    result, code = try_python_approach(python_prompt)

    # If it failed, try one refinement loop (Self-Correction)
    if result and result.get("stderr"):
        refine_prompt = (
            f"The previous Python code failed with error: {result['stderr']}\n"
            f"Original Task: {task}\n"
            f"Original Code:\n{code}\n\n"
            "Please fix the code and provide the corrected version. "
            "Output only the corrected code inside a ```python block."
        )
        result, code = try_python_approach(refine_prompt)

    if result and result.get("stdout"):
        # Clean up stdout: take the last line in case of extra prints
        lines = result["stdout"].strip().split('\n')
        return lines[-1].strip()

    # Strategy 2: Direct reasoning (for text/cipher/logic tasks where code is overkill or harder)
    # We ask for a 'Chain of Thought' to improve accuracy before the final answer
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this step by step. After your reasoning, provide the final answer "
        "on a new line starting with 'FINAL_ANSWER: '"
    )
    
    direct_resp = env.small(reasoning_prompt, temperature=0.0)
    if "FINAL_ANSWER:" in direct_resp:
        return direct_resp.split("FINAL_ANSWER:")[-1].strip().strip("'").strip('"')

    # Final Fallback: Just try to get the answer directly
    return env.small(f"Task: {task}\nAnswer only with the result:", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI agent developer. Your goal is to improve the 'solve' function "
        "to maximize the score on a variety of tasks including math, logic, counting, and ciphers.\n\n"
        "Current Score: " + str(report["score"]) + "\n"
        "Failed Tasks:\n" + cases + "\n\n"
        "Observations from failures:\n"
        "- Math/Counting: The model might miscount or miss logic (e.g., 'how many sisters does Charles's brother have?').\n"
        "- Hex/Bitwise: The model might miss signedness or formatting.\n"
        "- Ciphers: The model might struggle with string manipulation without code.\n"
        "- Python extraction: The code extraction logic must be robust.\n\n"
        "Improvement Ideas:\n"
        "1. Implement a more robust 'try-except-retry' loop for Python execution.\n"
        "2. Improve the prompt to encourage 'Chain of Thought' or 'Plan-then-Code'.\n"
        "3. Ensure the fallback mechanism (direct answer) is also high quality.\n"
        "4. Handle different ways the small model might return code (markdown vs plain text).\n\n"
        "Return the complete source code in one " + FENCE + "python block.\n\n"
        "CURRENT SOURCE:\n" + source
    )
    
    # Use the big model to generate the improvement
    improvement_suggestion = env.big(prompt)
    return extract(improvement_suggestion)
