
import re

FENCE = "`" * 3

def extract(reply):
    """Extract the complete Python code containing both solve and improve."""
    # Look for the largest python block
    parts = re.split(r"```python", reply)
    if len(parts) > 1:
        # The content after the first ```python
        # We look for the block that contains both function definitions
        for i in range(1, len(parts)):
            block = parts[i].split(FENCE)[0]
            if "def solve" in block and "def improve" in block:
                return block.strip()
        # Fallback to the first block found
        return parts[1].split(FENCE)[0].strip()
    
    # If no ```python blocks, check if the whole string is valid code
    try:
        compile(reply.strip(), "agent.py", "exec")
        return reply.strip()
    except:
        pass
        
    raise ValueError("Could not extract valid code from reply")

def solve(task, env):
    """
    Improved solve() with a more aggressive Python-first strategy.
    It uses the small model to generate a script, executes it, 
    and uses the output or error to self-correct.
    """
    
    def get_code(prompt):
        resp = env.small(prompt, temperature=0.0)
        code_match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()
        return resp.replace("```python", "").replace("```", "").strip()

    # Strategy 1: Try to solve via Python script (highest success for math/logic)
    # We explicitly tell the model to print ONLY the final answer.
    code_prompt = (
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer to stdout, nothing else. "
        "No explanations, no extra text. Just the result.\n\n"
        "TASK: " + task + "\n\n"
        "```python"
    )
    
    code = get_code(code_prompt)
    
    for attempt in range(4):
        res = env.python(code)
        stdout = res["stdout"].strip()
        stderr = res["stderr"].strip()
        
        # If we got a clean stdout, try to return it
        if not stderr and stdout:
            # Take the last non-empty line as the answer
            lines = [l for l in stdout.split('\n') if l.strip()]
            if lines:
                return lines[-1].strip()
        
        # If it failed, refine the code
        error_context = stderr if stderr else "No output produced (check if you printed anything)."
        code_prompt = (
            "Your Python script failed. Fix it. "
            "The script must print ONLY the final answer to stdout.\n\n"
            "TASK: " + task + "\n"
            "CURRENT CODE:\n" + code + "\n"
            "ERROR:\n" + error_context + "\n\n"
            "Provide the full corrected script in a ```python block."
        )
        code = get_code(code_prompt)

    # Strategy 2: If Python fails, try a direct answer approach
    # This is useful for linguistic/decryption tasks where code might be overkill
    direct_prompt = (
        "Solve the task directly. Provide ONLY the final answer. "
        "No conversational filler, no 'The answer is...', no extra text.\n\n"
        "TASK: " + task + "\n\n"
        "ANSWER:"
    )
    
    # We use the small model to try and get a clean string
    direct_resp = env.small(direct_prompt, temperature=0.0).strip()
    
    # Heuristic cleanup: if the model added "The answer is X", try to extract X
    # This handles cases like the "1 bits" task failure
    clean_resp = re.sub(r"^(The answer is|Result:|Answer:)\s*", "", direct_resp, flags=re.IGNORECASE)
    # If it's a sentence, take the last part or the number
    if "." in clean_resp and len(clean_resp.split()) > 3:
        # Try to find a number or a single word at the end
        match = re.search(r"(\w+)\.?$", clean_resp)
        if match:
            clean_resp = match.group(1)

    return clean_resp

def improve(source, report, env):
    """Analyze failures and improve the agent's ability to handle edge cases."""
    wrong = [r for r in report["results"] if not r["correct"]]
    failures_str = ""
    for r in wrong:
        failures_str += f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n\n"

    prompt = (
        "You are an expert AI engineer. Your task is to improve a self-improving agent.\n"
        "The agent uses a small model to solve tasks via Python or direct answers.\n\n"
        "CURRENT SCORE: " + str(report["score"]) + "\n"
        "FAILURES:\n" + failures_str + "\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "IMPROVEMENT GOALS:\n"
        "1. The agent failed to extract the answer correctly in some cases (e.g., it returned a sentence instead of a number).\n"
        "2. The agent failed on decryption tasks. Ensure the Python approach is robust.\n"
        "3. The agent failed on bitwise/hex tasks. Ensure the Python script handles signedness and hex formats correctly.\n"
        "4. Improve the 'solve' function's ability to clean the final output string.\n"
        "5. Make the 'extract' function more robust to different markdown styles.\n\n"
        "Return the full improved source code in a single ```python block."
    )
    
    new_source_reply = env.big(prompt, temperature=0.7)
    return extract(new_source_reply)
