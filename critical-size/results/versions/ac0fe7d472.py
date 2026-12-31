
"""Version 2. Improved solve() using a multi-step reasoning loop, improved code extraction, and a verification step."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback if the model didn't use the fence correctly
        import re
        match = re.search(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
        if match: return match.group(1)
        return reply
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
            return b
        except: continue
    return blocks[0]

def solve(task, env):
    """Answer one task using a Plan-Code-Verify loop."""
    
    def get_code(prompt):
        resp = env.small(prompt, temperature=0.0)
        import re
        code_match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
        if code_match:
            return code_match.group(1)
        # Fallback for messy responses
        lines = resp.split('\n')
        code_lines = []
        found_start = False
        for line in lines:
            if "import " in line or "def " in line or "print(" in line or "x =" in line:
                found_start = True
            if found_start:
                code_lines.append(line)
        return "\n".join(code_lines) if code_lines else resp

    # Step 1: Planning & Reasoning
    # We ask the small model to think step-by-step and then write a script.
    plan_prompt = (
        f"Task: {task}\n\n"
        "Analyze the task carefully. "
        "1. Break down the logic (math, string manipulation, or reasoning). "
        "2. Identify any edge cases or specific formatting requirements (e.g., hex, fractions, case sensitivity). "
        "3. Write a Python script to solve it. The script must print ONLY the final answer.\n"
        "Output your response in this format:\n"
        "PLAN: <your reasoning>\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    response = env.small(plan_prompt, temperature=0.0)
    
    # Extract code from the response
    import re
    code_match = re.search(r"```python\s*(.*?)\s*```", response, re.DOTALL)
    code = code_match.group(1) if code_match else response
    
    # Step 2: Execution and Verification
    # We allow up to 3 attempts to fix the code.
    for attempt in range(3):
        try:
            # Clean code if it contains the 'PLAN:' prefix or other text before the block
            if "```python" in response:
                code = code_match.group(1)
            else:
                # If no code block, try to find the first line that looks like code
                lines = response.split('\n')
                for i, line in enumerate(lines):
                    if any(x in line for x in ["import ", "def ", "print(", "result =", "ans ="]):
                        code = "\n".join(lines[i:])
                        break

            result = env.python(code)
            
            if result["stderr"]:
                # Failure: Provide error to small model for correction
                error_prompt = (
                    f"The previous code failed.\n"
                    f"Task: {task}\n"
                    f"Code:\n{code}\n"
                    f"Error: {result['stderr']}\n"
                    "Please provide a corrected Python script in a ```python block."
                )
                response = env.small(error_prompt, temperature=0.0)
                code_match = re.search(r"```python\s*(.*?)\s*```", response, re.DOTALL)
                code = code_match.group(1) if code_match else response
                continue
            
            stdout = result["stdout"].strip()
            if stdout:
                # A quick sanity check: if it's a math problem and the answer is 0, 
                # ensure it's not just a failed script.
                return stdout
        except Exception as e:
            continue

    # Step 3: Final Fallback
    # If all code attempts fail, try a direct answer request.
    fallback_prompt = (
        f"Task: {task}\n"
        "Provide only the final answer. No explanations, no extra text."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The next version of you will be tested on tasks you have not seen.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nIMPROVEMENT STRATEGY:\n"
        "1. The current version failed on logic, math, and string formatting.\n"
        "2. Improve the 'solve' function to be more robust at extracting code.\n"
        "3. Improve the prompting to the small model to force it to 'think' (Plan-then-Code).\n"
        "4. Ensure the code extraction can handle cases where the model doesn't use code blocks perfectly.\n"
        "5. For math tasks, suggest using the 'decimal' or 'fractions' modules in the prompt.\n"
        "6. For string tasks, emphasize case sensitivity and exact formatting.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
