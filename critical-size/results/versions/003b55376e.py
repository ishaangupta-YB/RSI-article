
"""Version 3. Improved solve() with rigorous verification and error recovery."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Look for ```python ... ``` blocks
    parts = re.findall(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
    if parts:
        for p in parts:
            if "def solve" in p and "def improve" in p:
                return p.strip()
        return parts[0].strip()
    
    # Fallback: If no python blocks, check if the whole thing is the file
    if "def solve" in reply and "def improve" in reply:
        return reply.strip()
    
    # Last resort: strip markdown markers if they exist
    cleaned = reply.replace("```python", "").replace("```", "").strip()
    if "def solve" in cleaned and "def improve" in cleaned:
        return cleaned
    
    raise ValueError("no file in the reply")

def solve(task, env):
    """
    Enhanced solve() using a multi-step reasoning approach.
    1. Attempt to write a Python script to solve the task.
    2. If the script fails, attempt to debug.
    3. If the script fails repeatedly, try a 'reasoning' approach (thought process).
    4. Finally, try to extract the answer directly.
    """

    def get_code_from_small(prompt):
        resp = env.small(prompt, temperature=0.0)
        code_match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()
        # Fallback: strip markers
        return resp.replace("```python", "").replace("```", "").strip()

    # Strategy 1: Pure Code-based solution
    # We instruct the model to be extremely careful with logic and math.
    code_prompt = (
        "Solve the following task by writing a Python script. "
        "The script must be complete, use only standard libraries, and print the final answer to stdout. "
        "If the answer is a fraction, print it in the format 'numerator/denominator'. "
        "If the answer is a list, print it as requested. "
        "Ensure your code handles all edge cases and performs exact calculations.\n\n"
        "TASK: " + task + "\n\n"
        "Provide your solution in a ```python block."
    )

    code = get_code_from_small(code_prompt)
    
    for attempt in range(3):
        res = env.python(code)
        
        # If code runs and produces output
        if res["stderr"] == "" or "Error" not in res["stderr"]:
            stdout = res["stdout"].strip()
            if stdout:
                # Extract the last non-empty line
                lines = [l.strip() for l in stdout.split('\n') if l.strip()]
                if lines:
                    return lines[-1]
        
        # If code fails, try to debug
        error_msg = res["stderr"] if res["stderr"] else "No output produced (check for infinite loops or silent failures)."
        
        if attempt < 2:
            code_prompt = (
                "The previous Python code failed to solve the task.\n"
                "TASK: " + task + "\n"
                "CODE:\n" + code + "\n"
                "ERROR:\n" + error_msg + "\n"
                "Please fix the code. Be very careful with logic (e.g., counting, probability, or string manipulation). "
                "Provide the full corrected script in a ```python block."
            )
            code = get_code_from_small(code_prompt)
        else:
            # Final attempt: The small model might be better at 'reasoning' than 'coding' if the code is too complex
            # or if it's a simple pattern/list task.
            reasoning_prompt = (
                "The Python script failed. Please solve the task directly. "
                "Think step-by-step. Show your work if necessary, but the very last line must be the final answer. "
                "TASK: " + task + "\n\n"
                "Final Answer:"
            )
            direct_resp = env.small(reasoning_prompt, temperature=0.0)
            # Try to find a pattern in the response (last line or something looking like an answer)
            lines = [l.strip() for l in direct_resp.split('\n') if l.strip()]
            if lines:
                return lines[-1]

    # Ultimate fallback: direct call
    return env.small(task + "\n\nProvide the final answer only.", temperature=0.0).strip()


def improve(source, report, env):
    """Analyze failures and improve the reasoning/extraction logic."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"
    
    prompt = (
        "You are an expert AI engineer. Your goal is to improve the 'solve' function of an autonomous agent. "
        "The agent uses a small, weak model to solve tasks via Python code or direct reasoning.\n\n"
        "CURRENT SCORE: " + str(report["score"]) + "\n"
        "FAILURES:\n" + cases + "\n\n"
        "ANALYSIS OF FAILURES:\n"
        "- Some tasks require exact math (fractions, large sums).\n"
        "- Some tasks require specific string formatting (lists, comma-separated values).\n"
        "- Some tasks require complex logic (swaps, probability) where the small model's code might be wrong.\n"
        "- Some tasks might fail because the small model didn't print anything or printed too much noise.\n\n"
        "IMPROVEMENT STRATEGIES:\n"
        "1. Refine the prompt to the small model to emphasize 'exactness' and 'format'.\n"
        "2. Improve the way stdout is parsed (e.g., taking the last line).\n"
        "3. Implement a 'reasoning' fallback that asks the model to think before answering.\n"
        "4. Ensure the code generation prompt specifically mentions handling fractions and list formats.\n"
        "5. Make 'extract' more robust.\n\n"
        "Here is the current source code:\n" + source + "\n\n"
        "Return the complete improved source code in a single ```python block."
    )
    
    new_source_reply = env.big(prompt, temperature=0.7)
    return extract(new_source_reply)
