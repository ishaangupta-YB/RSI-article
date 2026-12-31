
FENCE = "`"

def extract_code(reply):
    """Extract the first Python code block from a reply."""
    # Look for the start of the block
    start_idx = reply.find(f"{FENCE}python{FENCE}")
    if start_idx == -1:
        return None, None
    
    # Find the end
    end_idx = reply.find(f"{FENCE}{FENCE}", start_idx + 1)
    if end_idx == -1:
        # Maybe just one fence at the end?
        end_idx = start_idx + 100 # Fallback length
        # Or try to find the closing fence
        rest = reply[start_idx + 10:]
        if f"{FENCE}{FENCE}" in rest:
            end_idx = start_idx + 10 + rest.find(f"{FENCE}{FENCE}")
    
    if end_idx == -1:
        end_idx = len(reply)

    code = reply[start_idx + len(FENCE) + len("python") + 1 : end_idx]
    # Clean up potential leading/trailing whitespace/newlines inside the block
    lines = code.strip().split('\n')
    # Sometimes the model includes the fences in the string if not careful, 
    # but usually we want the content between them. 
    # The split logic above assumes the content starts after the first "```python```"
    # and ends before the next "```".
    
    return code, None

def extract_final_answer(reply):
    """Try to extract the final answer from a direct text reply."""
    lines = reply.strip().split('\n')
    # Take the last line as the answer
    return lines[-1].strip()

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: Ask the weak model to write a Python solution, then execute it.
    # This leverages the model's strength (writing code) instead of its weakness (math/logic).
    
    # Attempt 1: Ask for code
    prompt = f"""
You are a coding assistant. Solve the following problem:
{task}

Reply ONLY with the Python code required to solve it. Do not include any explanatory text outside the code block.
Enclose the code in triple backticks with 'python' after them.
Example format:
```python
# solution here
```
"""
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Try to extract code
    code, error = extract_code(reply)
    
    if code is None:
        # Fallback: Maybe it didn't use the block, try to find any python-like code or just assume text
        # For now, if extraction fails, we might try to just run whatever looks like code, 
        # but safer to fall back to direct answer parsing if code extraction is too brittle.
        # However, the instruction says "Reply ONLY with the Python code".
        # Let's try a regex approach to find python blocks if the split method fails.
        import re
        pattern = r'```python(.*?)```'
        match = re.search(pattern, reply, re.DOTALL)
        if match:
            code = match.group(1).strip()
        else:
            # If no code block, assume the user might have written the answer directly?
            # Or fail. Let's try to parse the "GOT" from the original logic if this fails completely.
            # But for robustness, let's just return the last line as a last resort if extraction fails completely.
            return extract_final_answer(reply)

    if not code:
        return extract_final_answer(reply)

    # Attempt to run the code
    # We have 6 runs. Let's try once.
    try:
        result = env.python(code)
        stdout = result.get("stdout", "")
        stderr = result.get("stderr", "")
        
        if stderr:
            # If there was an error, maybe the code needs fixing. 
            # For this simple agent, we just report the error or try to parse stdout if lucky.
            # But usually if stderr is there, the code failed.
            # We might try to fix it? No, too complex for 3 calls.
            # Return what we got or empty.
            if stdout:
                return stdout.strip()
            return f"Error: {stderr}"
        
        if stdout:
            # Extract the answer. It might be printed with text, but usually just the value.
            # We take the last line of stdout.
            lines = stdout.strip().split('\n')
            return lines[-1].strip()
            
    except Exception as e:
        pass

    # Fallback to direct answer extraction if code execution failed or produced no clean output
    # This handles cases where the model wrote a script that printed "The answer is 5" instead of 5.
    return extract_final_answer(reply)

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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract_code(env.big(prompt))
