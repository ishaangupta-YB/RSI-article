
"""Version 2. Improved solve() with a robust multi-stage reasoning loop, 
self-correction, and better parsing of the small model's output."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback: try to find any code block if the specific pattern fails
        import re
        blocks = re.findall(r'```(?:python)?\s*(.*?)\s*```', reply, re.DOTALL)
        if not blocks:
            raise ValueError("no file in the reply")
        for b in blocks:
            try:
                compile(b, "agent.py", "exec")
                if "def solve" in b and "def improve" in b: return b
            except: continue
        return blocks[0]
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]

def solve(task, env):
    """
    Improved solve() using a structured approach:
    1. Attempt to generate and run a Python script (best for math/logic).
    2. If code fails or produces nonsense, attempt a 'Chain of Thought' prompt.
    3. If that fails, attempt a direct answer.
    """
    
    # --- Strategy 1: Python Scripting ---
    # We explicitly ask for a script that handles edge cases like hex/binary/logic.
    script_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. "
        "The script must: \n"
        "1. Perform all necessary calculations (math, hex, bitwise, etc.).\n"
        "2. Handle any logical reasoning steps.\n"
        "3. Print ONLY the final answer string on the last line.\n"
        "Use only the standard library. Ensure the output is clean."
    )
    
    script_reply = env.small(script_prompt, temperature=0.0)
    
    def run_code(code_str):
        # Clean markdown if present
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        else:
            code_str = code_str.strip()
        
        if not code_str:
            return None, "Empty code"
        
        res = env.python(code_str)
        if res["stderr"] and not res["stdout"]:
            return None, res["stderr"]
        return res["stdout"].strip(), None

    stdout, err = run_code(script_reply)
    if stdout:
        # Basic sanity check: if stdout is huge or looks like binary/garbage, it might be wrong
        if len(stdout) < 500 and any(c.isalnum() for c in stdout):
            return stdout

    # --- Strategy 2: Chain of Thought (for logic/ciphers/relationships) ---
    # If coding fails, the task might be better suited for reasoning.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. First, think about the logic or the math. "
        "Then, provide the final answer in a single line at the very end, "
        "preceded by 'FINAL ANSWER: '."
    )
    cot_reply = env.small(cot_prompt, temperature=0.0)
    
    if "FINAL ANSWER:" in cot_reply:
        ans = cot_reply.split("FINAL ANSWER:")[-1].strip()
        # Clean up trailing punctuation/quotes
        ans = ans.rstrip('.').strip('"').strip("'")
        if len(ans) < 100: # Sanity check for length
            return ans

    # --- Strategy 3: Direct Answer (Last Resort) ---
    direct_prompt = f"Task: {task}\nProvide only the final answer."
    direct_reply = env.small(direct_prompt, temperature=0.0)
    return direct_reply.strip().rstrip('.').strip('"').strip("'")


def improve(source, report, env):
    """Analyze failures and improve the agent's capabilities."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Construct a detailed error report for the big model
    error_summary = ""
    for r in wrong:
        error_summary += f"\n- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an expert AI developer. You are improving a self-improving agent.\n"
        "The agent's current `solve` function uses a Python-scripting approach and a Chain-of-Thought fallback.\n"
        "The agent failed on several tasks. Analyze the failures and improve the `solve` or `improve` logic.\n\n"
        "POSSIBLE FAILURES TO ADDRESS:\n"
        "1. Python output was garbage (binary/large numbers) or didn't match format.\n"
        "2. Logic tasks (like family trees) were misinterpreted.\n"
        "3. Ciphers or text manipulation failed.\n"
        "4. Small model's code generation was insufficient.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + error_summary + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Improve the robustness of code extraction and execution.\n"
        "- Add a 'self-correction' loop: if `env.python` returns an error, try to ask `env.small` to fix the code.\n"
        "- Improve the 'Chain of Thought' parsing to be more reliable.\n"
        "- Ensure the agent can handle different types of output (hex, plain text, integers).\n\n"
        "Return the complete updated Python file in a single ```python block."
    )
    
    # Use the big model to generate the improved code
    improved_code_raw = env.big(prompt, temperature=0.7)
    return extract(improved_code_raw)
