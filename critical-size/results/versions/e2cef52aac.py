
import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Check if the whole reply is the code
    if "def solve" in reply and "def improve" in reply:
        # Check if it's wrapped in markdown
        code_match = re.search(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()
        return reply.strip()

    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback: check if the whole reply is just code
        if "def solve" in reply and "def improve" in reply:
            return reply.strip()
        raise ValueError("no file in the reply")
    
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
    Advanced solve() using a 'Program-Aided Reasoning' approach.
    Instead of just writing code, it attempts to construct a Python script 
    that performs exhaustive simulation or calculation to avoid mental math errors.
    """
    
    def get_code_from_small(prompt):
        resp = env.small(prompt, temperature=0.0)
        code_match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()
        # Remove common markdown artifacts if no block found
        clean = resp.replace("```python", "").replace("```", "").strip()
        return clean

    # Strategy 1: Code Generation with explicit instruction for logic and precision
    # We prompt the model to use Python for all calculations (especially math/probability).
    prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script.\n"
        "The script must:\n"
        "1. Use the 'fractions' module for any probability or fractional math to ensure exactness.\n"
        "2. Use integer arithmetic or high-precision logic where possible.\n"
        "3. Print ONLY the final answer to stdout.\n"
        "4. For combinatorial or dice problems, use loops or itertools to simulate/count exactly.\n\n"
        "TASK: " + task + "\n\n"
        "Provide your solution in a ```python block."
    )

    code = get_code_from_small(prompt)
    
    # We have up to 6 runs allowed by the environment
    for attempt in range(6):
        res = env.python(code)
        
        # Check if we got a valid stdout
        if res["stderr"] == "":
            stdout = res["stdout"].strip()
            if stdout:
                # Clean up common non-answer text (e.g., "The answer is 5")
                # We want the last meaningful string/number
                lines = [l.strip() for l in stdout.split('\n') if l.strip()]
                if lines:
                    ans = lines[-1]
                    # Basic cleanup of trailing punctuation
                    ans = ans.rstrip('.?!')
                    return ans
        
        # Error recovery
        error_msg = res["stderr"] if res["stderr"] else "No output produced. Ensure you print the result."
        
        if attempt < 4:
            # Refine the code
            prompt = (
                "The previous Python code failed.\n"
                "TASK: " + task + "\n"
                "CODE:\n" + code + "\n"
                "ERROR:\n" + error_msg + "\n"
                "Please fix the code. If the error was a logic error, re-think the mathematical approach. "
                "If it's a probability question, use 'itertools.product' to find the exact count. "
                "Provide the full corrected script in a ```python block."
            )
            code = get_code_from_small(prompt)
        else:
            # Last ditch effort: ask the small model for a direct answer
            # This is risky for math, but good for logic/riddles
            prompt = (
                "The Python script failed to solve the task. "
                "TASK: " + task + "\n"
                "ERROR: " + error_msg + "\n"
                "Please provide the final answer directly. If it's a number, just the number. "
                "If it's a fraction, use 'a/b' format."
            )
            return env.small(prompt, temperature=0.0).strip()

    return ""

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
        "Improve the 'solve' function. "
        "Key observations from failures:\n"
        "- Math errors: The model might be doing mental math instead of relying on Python code.\n"
        "- Probability errors: It missed exact counting (needs itertools/fractions).\n"
        "- Logic/Riddle errors: The code might not have been able to model the relationships.\n"
        "- Base conversion: Ensure it uses integer math for base conversion.\n\n"
        "Instructions for the new version:\n"
        "1. Strengthen the prompt to force the use of 'fractions' and 'itertools' for probability.\n"
        "2. Increase the number of code retry attempts.\n"
        "3. Improve the extraction of the answer from stdout.\n"
        "4. Add a specific instruction to the small model to 'think step-by-step' inside a comment in the code, "
        "which might help the small model's internal reasoning before it writes the logic.\n\n"
        "Here is the current source code:\n" + source + "\n\n"
        "Return the full improved source code in a single ```python block."
    )
    
    new_source_reply = env.big(prompt, temperature=0.7)
    return extract(new_source_reply)
