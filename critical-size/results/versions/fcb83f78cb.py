
"""Version 2. Improved solve() with a robust multi-strategy loop and better error handling."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback if no python fence is found
        if "def solve" in reply and "def improve" in reply:
            return reply.strip("` ")
        raise ValueError("no file in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]


def solve(task, env):
    """
    Improved solve() using a prioritized strategy loop:
    1. Python Simulation/Calculation (Highest success for math/logic/counting).
    2. Python Code Generation with error feedback (Self-correction).
    3. Small Model Reasoning (Fallback for linguistics/short logic).
    """

    # --- Strategy 1: Python-First Approach (Code Generation + Debugging) ---
    # We try to write a script. If it fails, we use the error to fix it.
    
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must print ONLY the final answer. "
        "For math, use exact calculations. For probability, print as a reduced fraction (e.g., 1/60). "
        "For counting, iterate or use formulas. For string problems, use logic. "
        "Do not include explanations. Just the code."
    )
    
    current_code = ""
    # Attempt 1: Initial code
    resp = env.small(code_prompt)
    if "```python" in resp:
        current_code = resp.split("```python")[1].split("```")[0].strip()
    elif "```" in resp:
        current_code = resp.split("```")[1].split("```")[0].strip()
    else:
        current_code = resp.strip()

    for attempt in range(3):  # Up to 3 attempts at running/fixing code
        try:
            result = env.python(current_code)
            if result["stderr"] == "" and result["stdout"].strip():
                # Potential success. Check if stdout is actually the answer.
                # We'll return it, but we could also try to verify it.
                return result["stdout"].strip()
            else:
                # Failed: use stderr to refine
                error_msg = result["stderr"]
                refine_prompt = (
                    f"The previous Python code failed.\n"
                    f"Code:\n{current_code}\n"
                    f"Error: {error_msg}\n"
                    f"Task: {task}\n"
                    "Please fix the code and provide the full corrected script. "
                    "Output only the code inside a python code block."
                )
                resp = env.small(refine_prompt)
                if "```python" in resp:
                    current_code = resp.split("```python")[1].split("```")[0].strip()
                else:
                    current_code = resp.strip()
        except Exception as e:
            break

    # --- Strategy 2: Small Model Reasoning (CoT) ---
    # If Python fails, we use the small model's reasoning capabilities.
    # We use a more structured CoT prompt.
    
    cot_prompt = (
        f"Task: {task}\n\n"
        "Analyze the task carefully. "
        "1. Break down the components (e.g., identify all items and their counts, or identify the relationship). "
        "2. Perform step-by-step calculation or logic. "
        "3. Double-check your result. "
        "Provide the final answer at the very end, preceded by 'Final Answer: '."
    )
    
    cot_resp = env.small(cot_prompt)
    if "Final Answer:" in cot_resp:
        return cot_resp.split("Final Answer:")[-1].strip()

    # --- Strategy 3: Final Fallback ---
    # Direct question to the model.
    return env.small(f"Task: {task}\nAnswer with only the final result.")


def improve(source, report, env):
    """Analyze failures and generate a more robust version of the agent."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_summary = ""
    for r in wrong:
        error_summary += (
            f"TASK: {r['task']}\n"
            f"EXPECTED: {r['expected']}\n"
            f"GOT: {r['got']}\n"
            f"ERROR: {r.get('error', 'N/A')}\n"
            "------------------\n"
        )

    prompt = (
        "You are an expert AI engineer. You are improving a self-improving agent.\n\n"
        "CURRENT AGENT CODE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + error_summary + "\n"
        "PREVIOUS HISTORY:\n" + str(report.get("history", [])) + "\n\n"
        "ANALYSIS OF FAILURES:\n"
        "1. Math/Counting: The agent failed to count correctly (e.g., butterflies/insects). This often happens if the code logic is flawed or the prompt doesn't emphasize total sum.\n"
        "2. Logic/Relationships: The agent failed on kinship (Alexander/Winter). This requires semantic understanding.\n"
        "3. Probability: The agent failed on dice odds. This requires precise fraction calculation in Python.\n"
        "4. Algorithmic: The agent failed on binary string swaps. This requires a correct algorithmic implementation in Python.\n\n"
        "IMPROVEMENT GOALS:\n"
        "- Improve the Python code generation prompt to be more explicit about 'total sum' and 'reduced fractions'.\n"
        "- Ensure the 'refine' loop in `solve` is robust.\n"
        "- Make the CoT prompt more rigorous for the small model.\n"
        "- If a task looks like a math/logic puzzle, prioritize a Python simulation that iterates through all possibilities or uses combinatorics.\n\n"
        "Return the complete, improved source code in a single ```python block."
    )
    
    # Use the big model to think of the architectural improvement
    improved_code_raw = env.big(prompt)
    return extract(improved_code_raw)

