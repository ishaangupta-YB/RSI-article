
"""Version 2. Improved solve() with a robust Python-first strategy, error-driven debugging, and multi-step reasoning."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]

def solve(task, env):
    """Answer tasks by prioritizing Python execution for logic, math, and transformations."""
    
    def run_python_attempt(prompt_text):
        """Helper to ask small model for code and run it."""
        resp = env.small(prompt_text, temperature=0.0)
        # Robust code extraction
        code = ""
        if "```python" in resp:
            code = resp.split("```python")[1].split("```")[0].strip()
        elif "```" in resp:
            code = resp.split("```")[1].split("```")[0].strip()
        else:
            # Try to find if it's just a code block without markers
            code = resp.strip()
        
        if not code:
            return None, None

        # Clean code: remove common non-code prefixes if they exist
        lines = code.splitlines()
        if lines and "import" not in lines[0] and "def" not in lines[0] and "print" not in lines[0]:
            # If the model included text before the code, try to find the first line that looks like code
            code_start = -1
            for i, line in enumerate(lines):
                if any(kw in line for kw in ["import ", "def ", "print(", "x = ", "return "]):
                    code_start = i
                    break
            if code_start != -1:
                code = "\n".join(lines[code_start:])

        try:
            res = env.python(code)
            if res["stderr"] == "":
                out = res["stdout"].strip()
                if out:
                    # Return the first non-empty line
                    return out.split('\n')[0], None
            return None, res["stderr"]
        except Exception as e:
            return None, str(e)

    # --- Strategy 1: Generate Python code to solve the task ---
    # We ask for a script that calculates the answer and prints it.
    code_prompt = (
        "Write a Python script to solve this task. The script must print the final answer to stdout. "
        "Use only the standard library. Do not include any explanations, only the code. "
        "Task: " + task
    )
    
    ans, err = run_python_attempt(code_prompt)
    if ans:
        return ans

    # --- Strategy 2: If code failed, try to debug the code (Self-Correction) ---
    # We use the second call to the small model to fix the error.
    if err:
        debug_prompt = (
            "The following Python code failed to solve the task.\n"
            "Task: " + task + "\n"
            "Code:\n" + code_prompt + "\n" # This is actually the original prompt context
            "Error: " + err + "\n"
            "Please provide a corrected Python script that prints the correct answer to stdout. "
            "Write only the code inside a markdown block."
        )
        # Note: Since we only have 3 calls total, we use the 2nd call for debugging.
        ans, err = run_python_attempt(debug_prompt)
        if ans:
            return ans

    # --- Strategy 3: Fallback to Direct Reasoning (CoT) ---
    # If Python fails or isn't suitable (e.g. simple text tasks), use CoT.
    cot_prompt = (
        "Solve the following task step by step. "
        "At the very end, provide your final answer on a new line starting with 'ANSWER: '.\n"
        "Task: " + task
    )
    resp = env.small(cot_prompt, temperature=0.0)
    if "ANSWER:" in resp:
        return resp.split("ANSWER:")[-1].strip()
    
    # Final attempt: raw small model response
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI engineer. You are improving a self-improving agent.\n"
        "The agent's goal is to solve tasks using a small, unreliable LLM (env.small) and a Python interpreter (env.python).\n\n"
        + env.doc + "\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "SCORE: " + str(report["score"]) + "\n"
        "FAILED TASKS:\n" + cases + "\n\n"
        "ANALYSIS OF FAILURES:\n"
        "1. Math/Probability: The agent might be failing to use Python for complex calculations (e.g., combinations/dice). "
        "Ensure the prompt for code generation is extremely explicit about using math/logic in Python.\n"
        "2. Caesar Cipher/Text: The agent might be trying to solve text tasks with Python code that is too complex or failing to extract the text. "
        "Ensure the code extraction logic is extremely robust.\n"
        "3. Base Conversion: Ensure the Python code logic is sound.\n"
        "4. General: The small model is limited to 3 calls. A robust 'solve' should use calls efficiently: "
        "Call 1: Attempt code. Call 2: If code fails, attempt debug. Call 3: If all else fails, CoT/Direct.\n\n"
        "IMPROVEMENT GOAL:\n"
        "Improve 'solve' to be more resilient to the small model's formatting errors and to better leverage Python for all logic-heavy tasks. "
        "Make the code extraction logic more aggressive. Improve the prompt sent to the small model to ensure it writes valid, executable Python."
        "\n\nReturn the full source code in a ```python block."
    )
    
    # Use the big model to generate the improvement
    return extract(env.big(prompt))
