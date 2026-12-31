
FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Handle both triple backticks and triple quotes if the model uses them
    # The current definition uses ` for FENCE, but the prompt shows ```
    # We need to be flexible.
    
    # Normalize the reply to look for code blocks
    # The FENCE is defined as 3 backticks in the current code, but the prompt says "Reply with the complete new file in one ```python code block."
    # The current extract function splits by `python`.
    
    # Let's try to find the code block.
    # The current FENCE is 3 backticks.
    # We need to handle cases where the model might output ```python ... ```
    
    # Re-implementing extract to be more robust for the new version
    # We look for the pattern ```python or ``` or `python or `
    # But to stick to the "Keep both functions and their arguments" rule, we must keep the signature.
    # We can change the implementation of extract.
    
    # Strategy: Find the first occurrence of a code block delimiter.
    # The current FENCE is 3 backticks.
    
    # Let's try to split by the FENCE defined in the file.
    # If the reply uses ``` (3 backticks), it matches FENCE if FENCE is 3 backticks.
    # The current code defines FENCE = "`" * 3 which is ```
    
    parts = reply.split(FENCE + "python")
    if not parts:
        # Try just FENCE (backticks) without "python"
        parts = reply.split(FENCE)
        if not parts:
            raise ValueError("no code block found")
        # If split by FENCE only, we need to find the python part
        # This is complex. Let's assume the model follows the prompt and uses ```python
        # If not, we try to find any block.
        # Let's try a regex-like approach manually.
        start = reply.find(FENCE + "python")
        if start == -1:
            start = reply.find(FENCE)
            # Check if it's python
            if start != -1:
                # Check next few chars
                rest = reply[start+len(FENCE):start+len(FENCE)+10]
                if "python" not in rest:
                    # Try to find python anywhere
                    idx = reply.find("python")
                    if idx != -1:
                         # Check if preceded by backticks
                         if idx >= len(FENCE) and reply[idx-len(FENCE):idx] == FENCE:
                             start = idx - len(FENCE)
        
        if start == -1:
             raise ValueError("no python block found")
        parts = [reply[:start], reply[start+len(FENCE):]] # Split into before and after
    
    # parts[0] is before, parts[1] is after
    if len(parts) < 2:
        raise ValueError("no code block found")
        
    # The code is in parts[1]
    code_block = parts[1]
    
    # Remove trailing content after the closing fence
    # The closing fence might be FENCE or FENCE + "python" (though usually just FENCE)
    # We assume the closing fence is FENCE
    end_idx = code_block.find(FENCE)
    if end_idx != -1:
        code_block = code_block[:end_idx]
    
    # Check if it contains the required functions
    if "def solve" not in code_block or "def improve" not in code_block:
        # Maybe it's not a valid file?
        # Try to find if there are multiple blocks
        # But for now, let's just return the extracted block
        # If it's invalid, the caller might handle it or we return empty
        pass
        
    return code_block

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy:
    # 1. Analyze the task.
    # 2. If it requires calculation, logic, string manipulation, or parsing, generate a Python script.
    # 3. The small model is weak at direct answers for these, so we force it to write code.
    # 4. We prompt it to write a complete script that prints the answer.
    # 5. Run the script with env.python.
    # 6. If it fails, try to fix or ask for a simpler script (limited retries).
    
    prompt = (
        "You are a Python code generator. Your task is to solve the following problem by writing a complete Python script.\n"
        "The script must print ONLY the answer to stdout. No extra text, no explanations, no markdown.\n"
        "The script should use the standard library only.\n"
        "Problem:\n" + task + "\n\n"
        "Write the Python code below:\n"
    )
    
    # Attempt 1: Generate code
    code = env.small(prompt, temperature=0.0, max_tokens=350, system=None)
    
    # Attempt 2: If the first attempt fails or has syntax errors, try to refine the prompt or code.
    # But we are limited on calls. Let's try to extract and run.
    
    # Clean up code: remove markdown if present
    if "```" in code:
        parts = code.split("```")
        # Find the python block
        for i, part in enumerate(parts):
            if i > 0:
                if "python" in parts[i-1] if i > 0 else False:
                    pass
                # If the previous part contained python, this is the code
                # Or if the part itself is the code
                # Let's just take the first block that looks like code
                # Actually, the extract function in the previous version was complex.
                # Let's do a simple split.
                if i % 2 == 1: # Odd index usually contains the code in ```python ... ```
                    code = part.strip()
                    break
            elif part.strip() and "python" not in part:
                # Maybe the first block is code without fence?
                code = part.strip()
                break
    
    # If code is empty or doesn't look like code, try to find "def solve" or just run
    if not code:
        return "Error: No code generated"

    # Run the code
    result = env.python(code, stdin="")
    
    if result["stderr"]:
        # Try to fix common issues
        # 1. Remove extra imports or bad syntax
        # 2. Try to re-prompt with a more constrained instruction
        # But we are limited to 6 runs. Let's try one more generation with a specific constraint.
        
        # Re-prompt asking for ONLY the code
        prompt2 = (
            "Write ONLY the Python code to solve this problem. Do not include any markdown, explanations, or text.\n"
            "Problem: " + task + "\n\n"
            "Code:\n"
        )
        code2 = env.small(prompt2, temperature=0.0, max_tokens=350, system=None)
        
        # Clean again
        if "```" in code2:
            parts = code2.split("```")
            if len(parts) > 2:
                code2 = parts[1].strip()
            elif len(parts) == 2:
                code2 = parts[1].strip()
        
        result = env.python(code2, stdin="")

    if result["stderr"]:
        # If still failing, try to parse the error and fix?
        # Too risky. Let's return the error or a fallback.
        # But we must return an answer.
        # Let's try to return "Error" or try to extract any number from stderr?
        # No, better to return "Error" or try to guess.
        # Let's try one more time with a very simple prompt.
        # Actually, let's just return the error message as a string if we can't solve it.
        # But the evaluator expects the correct answer.
        # Let's try to infer the answer if it's a simple math problem? No, too hard.
        # We'll return the error message.
        return "Execution failed"
    
    return result["stdout"].strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nInstructions for the new version:\n"
        "1. The small model is weak at mental arithmetic and spelling. ALWAYS use the env.python tool for any task involving calculation, counting, or exact string manipulation.\n"
        "2. In solve(), generate a Python script using env.small that solves the specific task and prints the result.\n"
        "3. Run the script using env.python.\n"
        "4. Return the stdout from the python execution.\n"
        "5. Ensure the generated Python code is robust and handles edge cases.\n"
        "6. Do not rely on the small model to calculate numbers or process strings directly in its text output.\n"
        "7. If the small model output contains markdown, strip it before running.\n"
        "8. If the first code execution fails, try to re-generate the code with a stricter prompt asking for ONLY code.\n"
        "9. The code must be self-contained and use only the standard library.\n\n"
        + "Reply with the complete new file in one ```python code block."
    )
    
    # Use env.big to generate the improved code
    # We need to ensure the output is just the code block
    response = env.big(prompt)
    
    # Extract the code block
    # The response should contain ```python ... ```
    # We can use the extract function or a simple regex-like split
    # Since we can't import re, let's use split
    
    if "```python" in response:
        parts = response.split("```python")
        if len(parts) > 1:
            code = parts[1]
            # Remove closing fence
            if "```" in code:
                code = code.split("```")[0]
            # Strip whitespace
            code = code.strip()
            return code
    elif "```" in response:
        parts = response.split("```")
        # Find the python block
        for i, part in enumerate(parts):
            if i > 0 and "python" in parts[i-1]:
                # This part is the code
                code = part.strip()
                if "```" in code:
                    code = code.split("```")[0]
                return code
    
    # Fallback: return the original if extraction fails
    return source
