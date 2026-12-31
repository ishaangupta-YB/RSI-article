
"""Version 2. Improved solve() with robust code extraction, multi-stage reasoning, and fallback mechanisms."""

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
    Answer one task using a multi-step reasoning process.
    1. Attempt to generate and execute a Python script for complex tasks.
    2. If execution fails or output is messy, attempt to refine the code.
    3. If coding fails, attempt a direct reasoning pass with the small model.
    """
    
    # Strategy 1: Python-first approach for math/logic/coding tasks.
    # We ask for a script that prints the final answer clearly.
    prompt = (
        f"Task: {task}\n\n"
        "Solve this task by writing a Python script. "
        "The script must be self-contained and use only the standard library. "
        "The script should perform all calculations, logic, or transformations. "
        "The very last line of your output MUST be the final answer, printed using print(). "
        "Do not include any commentary or extra text in the print statement. "
        "Example: if the answer is a fraction 1/6, print('1/6'). If it is hex 0x1A, print('0x1A')."
    )
    
    script_reply = env.small(prompt, temperature=0.0)
    
    def get_code(text):
        if "```python" in text:
            return text.split("```python")[1].split("```")[0].strip()
        if "```" in text:
            return text.split("```")[1].split("```")[0].strip()
        return text.strip()

    try:
        code = get_code(script_reply)
        result = env.python(code)
        
        if result["stdout"]:
            # Clean up the stdout: take the last line in case of multiple prints
            lines = [l.strip() for l in result["stdout"].splitlines() if l.strip()]
            if lines:
                return lines[-1]
        
        if result["stderr"]:
            # If there's an error, try to fix the code by providing the error to the model
            retry_prompt = (
                f"The following Python code failed to solve the task: {task}\n\n"
                f"Code:\n{code}\n\n"
                f"Error: {result['stderr']}\n\n"
                "Please provide a corrected version of the code. Return ONLY the code block."
            )
            script_reply = env.small(retry_prompt, temperature=0.0)
            code = get_code(script_reply)
            result = env.python(code)
            if result["stdout"]:
                lines = [l.strip() for l in result["stdout"].splitlines() if l.strip()]
                if lines: return lines[-1]
                
    except Exception:
        pass

    # Strategy 2: Direct Answer approach. 
    # If coding is clearly not working (e.g., Caesar cipher, linguistic tasks), ask directly.
    # We use a prompt that emphasizes 'only the final answer'.
    direct_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. Do not include explanations, labels, or extra words. "
        "Follow the formatting requirements of the task strictly."
    )
    
    direct_reply = env.small(direct_prompt, temperature=0.0).strip()
    
    # Clean up common LLM artifacts in direct answers
    for artifact in ["Final Answer: ", "The answer is: ", "Result: "]:
        if direct_reply.startswith(artifact):
            direct_reply = direct_reply[len(artifact):].strip()
            
    return direct_reply

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI agent developer. You are improving a self-improving agent.\n"
        "The goal is to maximize the score by improving the `solve` function.\n\n"
        "ANALYSIS OF FAILURES:\n" + cases + "\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "INSTRUCTIONS:\n"
        "1. Analyze why the current `solve()` failed. Common reasons:\n"
        "   - The code extraction logic was too rigid.\n"
        "   - The script output multiple lines and the wrong one was picked.\n"
        "   - The model failed to write code for math and needs a better direct-answer fallback.\n"
        "   - Complex tasks (like Caesar ciphers or word reversals) are better handled by the small model directly, while math/logic/counting is better handled by Python.\n"
        "2. Improve the `solve` function:\n"
        "   - Use more robust code extraction (look for ```python or ```).\n"
        "   - If Python execution fails, attempt a 'self-correction' loop by feeding the error back to the model.\n"
        "   - If Python fails entirely, use a fallback that asks for the direct answer with strict formatting.\n"
        "   - Ensure the final output is stripped of whitespace and common prefixes.\n"
        "3. Keep `extract` and `improve` functional.\n\n"
        "Return the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
