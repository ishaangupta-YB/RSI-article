
"""Version 2. Improved solve() with robust Python execution, error correction, and improved extraction."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback: look for triple backticks if FENCE is not used
        parts = reply.split("```python")[1:]
    if not parts: raise ValueError("no file in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            return b
        except (SyntaxError, ValueError): continue
    return blocks[0]

def solve(task, env):
    """
    Advanced solve strategy:
    1. Try Python script generation with a retry loop for debugging.
    2. Use CoT if Python fails or is not applicable.
    3. Use a strict extraction for the final answer.
    """
    
    def run_python_attempt(prompt, retries=2):
        for i in range(retries + 1):
            code_prompt = (
                f"{prompt}\n\n"
                "Write a Python script to solve this. The script must print ONLY the final answer to stdout. "
                "If the answer is a hex value, print it with the '0x' prefix. "
                "If the answer is a list, print it in the requested format. "
                "Provide the code inside a ```python block."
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
                continue

            result = env.python(code)
            if result["stderr"] == "":
                stdout = result["stdout"].strip()
                if stdout:
                    # Basic cleanup of common LLM noise in stdout
                    ans = stdout.split('\n')[0].strip()
                    # If the model outputted a boxed answer in stdout, clean it
                    if r'\boxed{' in ans:
                        import re
                        match = re.search(r'\\boxed\{(.*?)\}', ans)
                        if match: ans = match.group(1)
                    return ans
            else:
                # If it failed, try to use the error to fix the code
                prompt += f"\n\nYour previous code failed with error: {result['stderr']}. Please fix it."
        return None

    # Strategy 1: Python (High priority for math/logic/hex/dice)
    ans = run_python_attempt(f"Task: {task}")
    if ans:
        return ans

    # Strategy 2: Chain of Thought (Reasoning)
    cot_prompt = (
        f"Task: {task}\n\n"
        "Think step by step. Analyze the problem, perform calculations, and then state the final answer. "
        "The final answer must be clearly marked as 'Final Answer: <answer>'. "
        "Ensure the format matches the expected output (e.g., hex prefixes, comma-separated lists, fractions)."
    )
    cot_reply = env.small(cot_prompt)
    
    if "Final Answer:" in cot_reply:
        ans = cot_reply.split("Final Answer:")[-1].strip()
        # Clean up common LaTeX or extra punctuation
        ans = ans.replace(r'\boxed{', '').replace('}', '').strip('\"\' ')
        return ans

    # Strategy 3: Direct Fallback
    return env.small(f"Task: {task}\nReply with only the final answer.")

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent.\n"
        "The current agent's `solve` function is failing on specific edge cases:\n"
        "1. Hexadecimal formatting (missing 0x).\n"
        "2. List/String ordering or formatting.\n"
        "3. Complex probability/math.\n"
        "4. Extraction of answers from CoT.\n\n"
        "Improve the `solve` function to be more robust. Specifically:\n"
        "- Improve the Python code generation prompt to be more explicit about formatting (hex, lists, etc.).\n"
        "- Add a mechanism to handle stderr and retry with the error message.\n"
        "- Make the CoT answer extraction more resilient to LaTeX (like \\boxed{}).\n"
        "- Ensure the agent can handle tasks requiring specific string formats.\n\n"
        + env.doc
        + "\n\nCURRENT SOURCE:\n" + source
        + "\n\nREPORT:\n" + str(report)
        + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReturn the complete new file in one " + FENCE + "python code block."
    )
    
    # Use big model to generate the improvement
    new_source = env.big(prompt)
    return extract(new_source)
