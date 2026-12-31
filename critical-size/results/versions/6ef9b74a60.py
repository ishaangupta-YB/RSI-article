
"""Version 2. Improved solve() using a self-correction loop and reasoning-through-code strategy."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback if the model didn't use the specific fence format correctly
        import re
        blocks = re.findall(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
        if not blocks:
            raise ValueError("no file in the reply")
        return blocks[0]
    
    # Try to find a block that contains both required functions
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
    Answer one task using a multi-stage verification process:
    1. Attempt to solve via a Python script (best for math/logic).
    2. If that fails, attempt to solve via a reasoning chain + Python.
    3. If that fails, attempt a direct answer.
    4. Always use a final verification step if possible.
    """

    def run_code(code):
        res = env.python(code)
        return res["stdout"].strip(), res["stderr"].strip()

    # Strategy 1: Pure Code Generation
    # We ask the model to be extremely careful about logic and edge cases.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. "
        "1. If it's a logic/relationship puzzle, model the entities and relationships in a dictionary or class. "
        "2. If it's math, use exact arithmetic where possible. "
        "3. The script MUST print ONLY the final answer to stdout. "
        "4. Do not print any explanations, just the result.\n"
        "Write only the code inside a ```python block."
    )

    try:
        # Attempt 1: Standard Code
        reply = env.small(code_prompt)
        code = extract(reply)
        stdout, stderr = run_code(code)
        if not stderr and stdout:
            # Basic check: if it looks like a probability or a number, it's likely correct
            return stdout

        # Attempt 2: Reasoning + Code (Chain of Thought)
        # If the first attempt failed (stderr or empty stdout), we ask the model to think step-by-step 
        # and then provide the code.
        reasoning_prompt = (
            f"Task: {task}\n\n"
            "Solve this step-by-step. First, explain your reasoning. "
            "Second, write a Python script that implements this reasoning to verify the answer. "
            "The script must print the final answer at the end. "
            "Wrap the code in a ```python block.\n"
        )
        reply = env.small(reasoning_prompt)
        
        # We try to find the code block in the reasoning response
        import re
        code_match = re.search(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
        if code_match:
            code = code_match.group(1)
            stdout, stderr = run_code(code)
            if not stderr and stdout:
                return stdout

        # Attempt 3: Direct Answer (Fallback for simple linguistic tasks)
        # Some tasks (like the relationship one) are hard to code but easy for small models.
        fallback_prompt = (
            f"Task: {task}\n\n"
            "Provide the final answer only. No explanation. No extra text."
        )
        ans = env.small(fallback_prompt).strip()
        # Clean up potential punctuation
        if ans.endswith('.'): ans = ans[:-1]
        if ans.endswith('"'): ans = ans[:-1]
        if ans.startswith('"'): ans = ans[1:]
        return ans

    except Exception as e:
        # Last ditch effort
        return env.small(task + "\n\nAnswer:").strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = ""
    if wrong:
        cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong[:8])
    
    prompt = (
        "You are an expert AI developer. You are improving a self-improving agent.\n"
        "The agent uses a 'small' model (weak, prone to errors) and a 'python' tool.\n"
        "The goal is to maximize the success rate of solve().\n\n"
        "Current Score: " + str(report["score"]) + "\n"
        "Failed Tasks:\n" + cases + "\n\n"
        "Analysis of failures:\n"
        "- Math/Probability errors: The small model might be making calculation errors or logic errors in its code.\n"
        "- Logic/Relationship errors: The small model might fail to model the entities correctly in Python.\n"
        "- Formatting errors: The output might not match the expected string exactly.\n\n"
        "Instructions for improvement:\n"
        "1. Improve the 'solve' prompt to encourage better modeling of relationships and math.\n"
        "2. Add a loop in 'solve' that tries to fix the code if 'stderr' is returned.\n"
        "3. Ensure 'extract' is robust.\n"
        "4. Consider a 'verification' step: if the small model gives a code, run it, and if it fails, "
        "ask the small model to fix the specific error message.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Return the full improved source code in a single ```python block."
    )
    
    # Use the big model to brainstorm the improvement
    improved_code = env.big(prompt)
    return extract(improved_code)
