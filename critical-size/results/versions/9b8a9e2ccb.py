
"""Version 3. Improved solve() with iterative error correction, robust parsing, and specialized handling for math/counting."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try to find a block containing both solve and improve."""
    # Look for all python code blocks
    blocks = re.findall(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
    if not blocks:
        # Fallback to a simpler split if regex fails
        parts = reply.split("```python")
        if len(parts) > 1:
            for p in parts[1:]:
                b = p.split("```")[0]
                if "def solve" in b:
                    return b
        return reply # Last resort

    # Prioritize the block that looks like a complete script
    for b in blocks:
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]

def solve(task, env):
    """
    Enhanced solve strategy:
    1. Attempt to solve with a Python script (best for math/counting).
    2. If code fails or errors, use the error message to fix the code (Self-Correction).
    3. If code is not suitable (linguistic/logic), use Chain of Thought.
    4. Use a final fallback for direct answers.
    """

    def run_code(code):
        res = env.python(code)
        return res["stdout"].strip(), res["stderr"].strip()

    def solve_via_python(prompt_suffix, max_attempts=3):
        current_prompt = (
            f"Task: {task}\n\n"
            f"{prompt_suffix}\n"
            "Write a Python script to solve this. "
            "IMPORTANT: The script must print ONLY the final answer to stdout. "
            "No explanations, no extra text. Wrap code in ```python block."
        )
        
        for attempt in range(max_attempts):
            reply = env.small(current_prompt)
            code = extract(reply)
            if not code:
                continue
            
            stdout, stderr = run_code(code)
            
            if not stderr and stdout:
                # Clean common formatting issues
                ans = stdout.strip().split('\n')[0]
                # If it's a float like 1.0, but expected is 1, we might need to clean it
                # but we'll leave it for now and let the system handle it or try to refine.
                return ans
            
            # If we have stderr, try to fix the code
            error_msg = stderr if stderr else "No output produced."
            current_prompt = (
                f"Your previous Python code failed.\n"
                f"Task: {task}\n"
                f"Error: {error_msg}\n"
                f"Code attempted:\n{code}\n\n"
                "Please fix the code and provide the full corrected script. "
                "Ensure it prints ONLY the final answer to stdout. "
                "Wrap code in ```python block."
            )
        return None

    # Strategy 1: Python-First (Heavy lifting for math, probability, counting)
    # We provide a prompt that specifically asks for precise handling of math/fractions/counting.
    py_prompt = (
        "Solve this using Python. "
        "If it involves counting characters, use string methods. "
        "If it involves probability or large numbers, use the 'fractions' module for exact results. "
        "If it involves math, use exact arithmetic. "
        "The script must print only the final answer."
    )
    
    result = solve_via_python(py_prompt)
    if result:
        # Post-process: if result is "1.0" and it's a simple integer task, try to strip .0
        # However, the task might expect 1.0. We'll be careful.
        return result

    # Strategy 2: Chain of Thought (Logic/Reasoning)
    # For tasks where code might be overkill or the model struggles to write the right script.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. Think carefully about the relationships and logic. "
        "After your reasoning, provide the final answer clearly. "
        "The final answer should be a single value/string/phrase."
    )
    reply = env.small(cot_prompt)
    
    # Try to extract a single line at the end that looks like an answer
    lines = [l.strip() for l in reply.split('\n') if l.strip()]
    if lines:
        # Heuristic: the last line or the line after 'Answer:'
        for line in reversed(lines):
            if any(keyword in line.lower() for keyword in ["answer:", "is:", "result:"]):
                ans = line.split(':')[-1].strip()
                return ans.strip('." ')
        return lines[-1].strip('." ')

    # Strategy 3: Direct Fallback
    return env.small(f"Task: {task}\nFinal Answer:").strip().strip('." ')


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = ""
    if wrong:
        cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong[:10])
    
    prompt = (
        "You are an expert AI developer improving a self-improving agent.\n"
        "The agent uses a 'small' model (weak, prone to errors) and a 'python' tool.\n"
        "The goal is to maximize the success rate of solve().\n\n"
        "Current Score: " + str(report["score"]) + "\n"
        "Failed Tasks:\n" + cases + "\n\n"
        "Observations from failures:\n"
        "- Some math tasks (like probability) failed because the model returned a float instead of a fraction. Suggest using 'fractions.Fraction'.\n"
        "- Some logic tasks (like the sister/brother puzzle) failed because the model tried to list names instead of counting.\n"
        "- Some counting tasks failed due to off-by-one errors.\n"
        "- Some math subtraction tasks (360/60 - 350/70) failed because of sign errors.\n\n"
        "Instructions for improvement:\n"
        "1. Improve 'solve_via_python' to include a loop that uses the 'stderr' to self-correct the code.\n"
        "2. In the Python prompt, explicitly instruct the model to use 'fractions.Fraction' for probabilities and 'exact arithmetic'.\n"
        "3. In the Python prompt, tell it to use 'len()' or string counting for text tasks.\n"
        "4. Improve 'extract' to be more robust.\n"
        "5. Ensure 'solve' handles the output of the small model carefully (cleaning quotes, periods, etc.).\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Return the full improved source code in a single ```python block."
    )
    
    improved_code = env.big(prompt)
    return extract(improved_code)
