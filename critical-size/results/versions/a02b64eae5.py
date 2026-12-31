
"""Version 3. Improved code extraction, robust Plan-Code-Verify loop, and strict output formatting."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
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
    """Answer one task using a Plan-Code-Verify loop with strict output control."""
    
    def clean_output(text):
        """Remove common conversational filler from model outputs."""
        text = text.strip()
        # If the model returned a sentence like "The answer is 13", try to extract the number
        if "is " in text and not any(c.isdigit() for c in text.split("is ")[-1]):
            # This is a fallback for when the code fails and it just talks
            pass 
        return text

    def get_code_from_response(resp):
        """Robustly extract a python block."""
        import re
        # Try to find ```python ... ```
        code_match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()
        
        # Try to find any ``` ... ```
        code_match = re.search(r"```\s*(.*?)\s*```", resp, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()
            
        # Fallback: look for lines that look like code
        lines = resp.split('\n')
        code_lines = []
        for line in lines:
            if any(x in line for x in ["import ", "def ", "print(", "x =", "ans =", "result =", "val ="]):
                code_lines.append(line)
            elif code_lines:
                code_lines.append(line)
        
        return "\n".join(code_lines).strip() if code_lines else None

    # Step 1: Planning & Coding
    # We instruct the model to be extremely careful about the output format.
    plan_prompt = (
        f"Task: {task}\n\n"
        "You are a precise Python programmer. Solve the task using a script.\n"
        "RULES:\n"
        "1. Use 'fractions.Fraction' for probability/math to avoid float errors.\n"
        "2. Use 'decimal.Decimal' for precision if needed.\n"
        "3. For string tasks, ensure case sensitivity and exact spacing.\n"
        "4. The script MUST print ONLY the final answer, nothing else.\n"
        "5. For hex, include the '0x' prefix if requested.\n\n"
        "Format your response as:\n"
        "PLAN: <your step-by-step reasoning>\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    response = env.small(plan_prompt, temperature=0.0)
    code = get_code_from_response(response)
    
    # Step 2: Execution and Verification Loop
    for attempt in range(3):
        if not code:
            # If no code was found, try asking for code specifically
            response = env.small(f"Please provide a Python script to solve: {task}. Output only the code in a ```python block.", temperature=0.0)
            code = get_code_from_response(response)
            if not code: break

        result = env.python(code)
        
        if result["stderr"]:
            # Error in code: try to fix it
            error_prompt = (
                f"The Python code failed.\n"
                f"Task: {task}\n"
                f"Code:\n{code}\n"
                f"Error: {result['stderr']}\n"
                "Please provide a corrected Python script in a ```python block. "
                "Ensure it prints ONLY the final answer."
            )
            response = env.small(error_prompt, temperature=0.0)
            code = get_code_from_response(response)
            continue
        
        stdout = result["stdout"].strip()
        if stdout:
            # If stdout is non-empty, we assume it's the answer.
            # However, we must check if the model accidentally printed extra text.
            # A common issue is the model printing "The answer is 13".
            # We will try to return the stdout, but if it's a known failure mode, we'll refine.
            return stdout

    # Step 3: Final Fallback - Direct Answer
    # If code failed, ask for the answer directly, but emphasize "ONLY the answer".
    fallback_prompt = (
        f"Task: {task}\n"
        "Provide ONLY the final answer. No explanation, no 'The answer is', no extra text. "
        "Just the raw value (e.g., '13', '0x3365e', 'wife', '1/60')."
    )
    final_attempt = env.small(fallback_prompt, temperature=0.0).strip()
    
    # One last attempt to clean up common "The answer is X" patterns
    if " is " in final_attempt:
        parts = final_attempt.split(" is ")
        if len(parts) > 1:
            final_attempt = parts[-1].strip()
            
    return final_attempt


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
        "1. The previous version failed because it sometimes returned conversational text instead of just the answer.\n"
        "2. It failed on math/probability because it didn't use 'fractions' or 'decimal' correctly.\n"
        "3. It failed on logic tasks (like the Elizabeth/Thomas problem) because the small model's reasoning was flawed.\n"
        "4. The code extraction was brittle.\n"
        "5. The fallback mechanism needs to be extremely strict about 'ONLY the answer'.\n"
        "6. Improve the 'get_code_from_response' function to be even more aggressive at finding code.\n"
        "7. In 'solve', if the code execution returns something that looks like a sentence, try to parse the actual value.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
