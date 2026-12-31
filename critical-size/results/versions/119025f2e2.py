
"""Version 2. Improved solve() with multi-step reasoning, robust code extraction, and a fallback logic loop."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback: try to find any block if the specific header is missing
        blocks = re.findall(r"```(?:python)?\s*(.*?)\s*```", reply, re.DOTALL)
        if not blocks: return reply
        return blocks[0]
    
    # Try the largest block first
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
            return b
        except: continue
    return blocks[0]

def solve(task, env):
    """
    Solve task using a tiered approach:
    1. Attempt to write a Python script for calculation/logic.
    2. If Python fails, use a "Chain of Thought" reasoning prompt via small model.
    3. If that fails, attempt a direct answer.
    """
    
    def get_code(prompt):
        resp = env.small(prompt, temperature=0.0)
        # Robust regex for code extraction
        match = re.search(r"```(?:python)?\s*(.*?)\s*```", resp, re.DOTALL)
        if match:
            return match.group(1).strip()
        # If no markdown, check if the response looks like code (no prose)
        if len(resp) < 500 and ("print" in resp or "import" in resp or "=" in resp):
            return resp.strip()
        return None

    # --- STRATEGY 1: Python Execution ---
    # We ask the model to think step-by-step inside the code to improve accuracy.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. "
        "To ensure accuracy, write the logic clearly. "
        "The script must print ONLY the final answer on the last line. "
        "If the task involves math, use variables. If it's a string task, use string methods. "
        "Example: For 'What is 2+2?', print(2+2)."
    )
    
    code = get_code(code_prompt)
    if code:
        for attempt in range(2): # Up to 2 attempts to fix code
            result = env.python(code)
            if result["stderr"] == "":
                stdout = result["stdout"].strip()
                if stdout:
                    # Basic check to see if we got a valid-looking answer
                    return stdout.split('\n')[-1]
            
            # Fix attempt
            code = get_code(f"The following Python code failed:\n{code}\nError: {result['stderr']}\n"
                            "Fix it and return ONLY the corrected code block.")
            if not code: break

    # --- STRATEGY 2: Chain of Thought (Small Model) ---
    # If code fails, the model might be better at reasoning if prompted to "think"
    cot_prompt = (
        f"Task: {task}\n\n"
        "Let's think step by step. First, analyze the task. "
        "Second, perform the necessary calculations or transformations. "
        "Third, provide the final answer. "
        "Your final answer must be on the very last line, preceded by 'Final Answer: '."
    )
    
    cot_resp = env.small(cot_prompt, temperature=0.0)
    if "Final Answer:" in cot_resp:
        final_part = cot_resp.split("Final Answer:")[-1].strip()
        # Clean up potential trailing punctuation from the model
        return final_part.strip(' .?!')

    # --- STRATEGY 3: Direct Fallback ---
    # Last ditch effort: just ask for the answer.
    direct_prompt = f"Task: {task}\nProvide only the final answer."
    return env.small(direct_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Analyze failures and improve the solve/extract logic."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Categorize errors for the LLM to understand patterns
    error_summary = ""
    if wrong:
        error_summary = "\n".join([
            f"Task: {r['task']}\nExpected: {r['expected']}\nGot: {r['got']}\n" 
            for r in wrong[:10]
        ])

    prompt = (
        "You are an expert Python developer improving an autonomous agent.\n"
        "The agent's goal is to solve diverse tasks (math, logic, spelling, coding, etc.) using a small, weak model (env.small) and a Python interpreter (env.python).\n\n"
        "CURRENT PERFORMANCE:\n"
        f"Score: {report['score']}\n"
        f"Errors:\n{error_summary}\n\n"
        "INSTRUCTIONS:\n"
        "1. Improve the `solve` function. The current version fails on logic, string manipulation, and complex math.\n"
        "2. The small model is unreliable. Use Python code as much as possible to handle math and logic.\n"
        "3. Improve the 'Chain of Thought' prompting if the Python approach fails.\n"
        "4. Make `extract` more robust to different markdown styles.\n"
        "5. Ensure the agent handles different answer formats (hex, fractions, strings) by being careful with how it parses `env.python` output.\n\n"
        "YOUR CURRENT CODE:\n"
        f"{source}\n\n"
        "Return the full improved code in a single ```python block."
    )
    
    # Use the big model to generate the improvement
    improved_code = env.big(prompt, temperature=0.7)
    return extract(improved_code)

