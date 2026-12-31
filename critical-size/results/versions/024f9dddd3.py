
"""Version 2. Improved solve() with robust verification and error-correction loops."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")[1:]
        blocks = []
        for p in parts:
            if "```" in p:
                blocks.append(p.split("```")[0])
            else:
                blocks.append(p)
        for b in blocks:
            try:
                compile(b, "agent.py", "exec")
                if "def solve" in b and "def improve" in b:
                    return b.strip()
            except:
                continue
        return blocks[0].strip()
    return reply.strip()


def solve(task, env):
    """
    Improved solve() using a systematic trial-and-error approach:
    1. Code-First: Try to write a Python script to calculate or process.
    2. Verification: If code runs, verify the output. If not, try to fix it.
    3. Reasoning-First: If code fails, use CoT reasoning.
    4. Final attempt: Use a very specific prompt for the small model.
    """

    def run_python_attempt(code_prompt):
        # Try to get code from small model
        code_resp = env.small(code_prompt)
        # Clean code
        if "```python" in code_resp:
            code_resp = code_resp.split("```python")[1].split("```")[0]
        elif "```" in code_resp:
            code_resp = code_resp.split("```")[1].split("```")[0]
        code = code_resp.strip()
        
        for _ in range(3):  # Up to 3 attempts to fix code
            res = env.python(code)
            if res["stderr"] == "" and res["stdout"].strip():
                return res["stdout"].strip(), True
            if res["stderr"] != "":
                # Try to fix the code using the error message
                fix_prompt = (
                    f"The following Python code failed with error: {res['stderr']}\n"
                    f"Code:\n{code}\n"
                    f"Task: {task}\n"
                    "Fix the code and return only the corrected Python code."
                )
                code_resp = env.small(fix_prompt)
                if "```python" in code_resp:
                    code = code_resp.split("```python")[1].split("```")[0].strip()
                elif "```" in code_resp:
                    code = code_resp.split("```")[1].split("```")[0].strip()
                else:
                    code = code_resp.strip()
            else:
                break
        return None, False

    # Strategy 1: Python Code (High precision for math/logic/ciphers/lists)
    # We ask for a script that handles the logic and prints the final answer.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must print ONLY the final answer "
        "to stdout. For math, use fractions if requested. For ciphers, decrypt it. "
        "For lists, manipulate them as requested. Output the exact string required."
    )
    
    ans, success = run_python_attempt(code_prompt)
    if success:
        return ans

    # Strategy 2: Chain of Thought Reasoning (For semantic/relationship tasks)
    cot_prompt = (
        f"Task: {task}\n\n"
        "Analyze the task carefully. If it's a relationship, trace the family tree. "
        "If it's a cipher, try different shifts. If it's a list, follow the order exactly. "
        "Provide your reasoning, then end with 'Final Answer: <answer>'."
    )
    cot_resp = env.small(cot_prompt)
    if "Final Answer:" in cot_resp:
        return cot_resp.split("Final Answer:")[-1].strip()

    # Strategy 3: Direct small model call with strict formatting
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Respond with only the final answer and nothing else."
    )
    return env.small(fallback_prompt)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    for r in wrong:
        error_analysis += (
            f"TASK: {r['task']}\n"
            f"EXPECTED: {r['expected']}\n"
            f"GOT: {r['got']}\n"
            f"ERROR: {r.get('error', 'N/A')}\n\n"
        )

    prompt = (
        "You are an expert AI engineer. The agent is failing on specific types of tasks. "
        "Analyze the failures and improve the `solve` function.\n\n"
        "Common failure modes identified:\n"
        "- Math: Precision issues (use Python's `fractions` module).\n"
        "- Ciphers: Small model fails at shifting; Python is better.\n"
        "- Logic/Relations: Small model misinterprets relationships; needs better CoT.\n"
        "- Formatting: Small model adds extra text; needs stricter prompt/parsing.\n\n"
        "Improvement ideas:\n"
        "1. Enhance the Python script generation to be more robust (e.g., import `fractions`, `itertools`).\n"
        "2. Implement a better 'fix-it' loop for Python errors.\n"
        "3. Improve the parsing of the 'Final Answer:' tag.\n"
        "4. If the task involves a cipher, explicitly tell the model to use a loop to test shifts.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "REPORT:\n" + str(report) + "\n\n"
        "FAILED TASKS ANALYSIS:\n" + error_analysis + "\n\n"
        "Return the full improved source code in a single ```python block."
    )
    
    return extract(env.big(prompt))
