
"""Version 2. Improved solve() with a robust scratchpad/reasoning loop and better extraction."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback: check if the whole reply is just code
        if "def solve" in reply and "def improve" in reply:
            return reply.strip()
        raise ValueError("no file in the reply")
    
    # Try to find the block that contains both functions
    blocks = []
    # The first part after the first ```python
    blocks.append((FENCE + "python").join(parts).rsplit(FENCE, 1)[0])
    # Individual blocks
    for p in parts:
        blocks.append(p.split(FENCE, 1)[0])
        
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b.strip()
        except Exception:
            continue
    return blocks[0].strip()

def solve(task, env):
    """
    Enhanced solve() using a multi-step reasoning approach.
    1. Generate a Python script to solve the problem.
    2. If the script fails or produces no output, use a 'scratchpad' approach 
       where the small model writes out steps and then code.
    """
    
    def get_code_from_small(prompt):
        resp = env.small(prompt, temperature=0.0)
        # Look for python blocks
        code_match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()
        # Fallback to stripping markers
        return resp.replace("```python", "").replace("```", "").strip()

    # Initial prompt: Force the model to think and then write code.
    # We ask for a script that handles the logic and prints the exact answer.
    prompt = (
        "Solve the following task by writing a Python script. "
        "The script must be complete, use only standard libraries, and print the final answer to stdout.\n\n"
        "TASK: " + task + "\n\n"
        "Provide your solution in a ```python block."
    )

    code = get_code_from_small(prompt)
    
    # We have up to 3 attempts at running the code via env.python
    for attempt in range(3):
        res = env.python(code)
        
        if res["stderr"] == "":
            stdout = res["stdout"].strip()
            if stdout:
                # Return the last line of stdout in case of extra prints
                return stdout.split('\n')[-1].strip()
        
        # If we are here, the code failed or produced no output.
        # We ask the small model to debug or refine.
        error_msg = res["stderr"] if res["stderr"] else "No output produced."
        
        # If it's the last attempt, we also try to ask the model for a direct answer
        if attempt == 2:
            prompt = (
                "The Python script failed to provide an answer. "
                "Task: " + task + "\n"
                "Error: " + error_msg + "\n"
                "Please provide the final answer directly without code."
            )
            return env.small(prompt, temperature=0.0).strip()

        prompt = (
            "The previous Python code failed to solve the task.\n"
            "TASK: " + task + "\n"
            "CODE:\n" + code + "\n"
            "ERROR:\n" + error_msg + "\n"
            "Please fix the code and provide the full corrected script in a ```python block."
        )
        code = get_code_from_small(prompt)

    # Final fallback: try a direct answer if all code attempts failed
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Analyze failures and improve the reasoning/extraction logic."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"
    
    prompt = (
        "You are an AI developer improving a self-improving agent. "
        "The current agent uses a small model to write Python code to solve tasks.\n\n"
        "The agent's current score is: " + str(report["score"]) + "\n"
        "Failures:\n" + cases + "\n"
        "Improve the 'solve' function to be more robust. "
        "Consider: \n"
        "1. Better handling of different output formats (hex, decimals, floats).\n"
        "2. Better error recovery when the small model's code fails.\n"
        "3. If the task is mathematical, ensure the code uses high precision or correct types.\n"
        "4. Ensure the 'extract' function is extremely resilient.\n\n"
        "Here is the current source code:\n" + source + "\n\n"
        "Return the full improved source code in a single ```python block."
    )
    
    # Use the big model to brainstorm and write the new source
    new_source_reply = env.big(prompt, temperature=0.7)
    return extract(new_source_reply)

