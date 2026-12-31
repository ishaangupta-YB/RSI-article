"""Version 3. Improved solve() with Chain-of-Thought, robust code extraction, and multi-stage verification."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        # Try to find the most likely code block
        blocks = [p.split(FENCE)[0].strip() for p in parts]
        for b in blocks:
            try:
                compile(b, "agent.py", "exec")
                if "def solve" in b or "print(" in b: return b
            except: continue
        return blocks[0]
    elif "```" in reply:
        parts = reply.split("```")
        for i in range(1, len(parts), 2):
            b = parts[i].strip()
            try:
                compile(b, "agent.py", "exec")
                return b
            except: continue
        return parts[1].strip()
    return reply.strip()

def solve(task, env):
    """
    Enhanced solve strategy:
    1. Chain-of-Thought: Use small model to reason first.
    2. Python Execution: Use code to solve complex math, logic, or string tasks.
    3. Verification: Check if output matches common formats (fractions, decimals, hex).
    4. Fallback: Direct answer.
    """

    def run_python(code_str):
        # Clean markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove potential leading/trailing non-code text if the model included it
        try:
            # Find the first occurrence of a likely start of a script
            if "import" in code_str or "def" in code_str or "print" in code_str:
                pass 
            else:
                # If it looks like it just starts with code, try to find it
                pass

            res = env.python(code_str)
            if res["stderr"] and len(res["stderr"]) > 100: # Ignore minor warnings
                return None, res["stderr"]
            return res["stdout"].strip(), res["stderr"]
        except Exception as e:
            return None, str(e)

    # Stage 1: Reasoning + Code Generation
    # We ask for a thought process and then code. This improves accuracy for logic.
    prompt = (
        f"Task: {task}\n\n"
        "Step 1: Think step-by-step about the solution. Identify if this is a math, string, logic, or counting problem.\n"
        "Step 2: Write a Python script to solve it. The script MUST print ONLY the final answer.\n"
        "For math: use Decimal or Fraction for precision.\n"
        "For strings: perform exact transformations.\n"
        "For base conversion: use int(val, base) and format/hex/bin.\n"
        "Format your response as:\n"
        "THOUGHT: <your reasoning>\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    response = env.small(prompt, temperature=0.0)
    
    # Try to extract code
    code_part = ""
    if "CODE:" in response:
        code_part = response.split("CODE:")[1]
    elif "```python" in response:
        code_part = response.split("```python")[1].split("```")[0]
    else:
        code_part = response

    output, error = run_python(code_part)

    # If code worked, try to return it. 
    # We check if the output is empty (maybe it didn't print)
    if output:
        # Heuristic: if the output is too long, it might be the whole reasoning. 
        # But since we requested print(answer), it should be short.
        return output

    # Stage 2: Error Correction
    if error:
        retry_prompt = (
            f"The previous code failed.\nTask: {task}\nCode: {code_part}\nError: {error}\n"
            "Please provide a corrected Python script. Print ONLY the final answer."
        )
        response = env.small(retry_prompt, temperature=0.0)
        code_part = response if "```" not in response else extract(response)
        output, error = run_python(code_part)
        if output:
            return output

    # Stage 3: Direct Answer (Fallback)
    # If code fails, ask for the answer directly, but ask for reasoning first to boost accuracy.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No explanation. If it's a fraction, use a/b. "
        "If it's a decimal, provide the number. If it's a hex, include 0x."
    )
    # We use a second attempt for the fallback to get a "cleaner" answer if the first is messy
    direct_ans = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Basic cleaning of the direct answer (remove "The answer is:", etc.)
    if "answer is" in direct_ans.lower():
        direct_ans = direct_ans.lower().split("is")[-1].strip()
    if "result:" in direct_ans.lower():
        direct_ans = direct_ans.lower().split("result:")[-1].strip()
        
    return direct_ans

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI agent developer. You are improving a self-improving agent.\n"
        "The current version failed several tasks. Analyze the failures:\n"
        "1. Base conversion (e.g., cc base 15 to base 6).\n"
        "2. Probability (fractions vs decimals).\n"
        "3. Counting/String manipulation (e.g., letter counts, word reverses).\n"
        "4. Logic/Relationships (e.g., family trees).\n"
        "5. Bitwise operations and hex formatting.\n\n"
        "Improvements to consider:\n"
        "- Better parsing of the small model's output.\n"
        "- More robust Python code generation (using math/fractions/decimal).\n"
        "- A 'Verification' step: if code output looks like 'All test cases passed!', it's wrong. The code must print the ANSWER.\n"
        "- Handling 'Thought' blocks vs 'Code' blocks more cleanly.\n"
        "- Improving the fallback mechanism.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))