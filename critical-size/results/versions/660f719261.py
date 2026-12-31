
"""Version 2. Improved solve() with a robust execution loop, error-aware retries, and a focus on code-based reasoning for math and logic."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        if not parts: raise ValueError("no file in the reply")
        # Try to find the block that contains both required functions
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
        for b in blocks:
            try: 
                compile(b, "agent.py", "exec")
                if "def solve" in b and "def improve" in b: return b
            except: continue
            if "def solve" in b and "def improve" in b: return b
        return blocks[0]
    return reply.strip()

def solve(task, env):
    """
    Answer one task using a structured approach:
    1. Attempt to write and run a Python script for complex reasoning.
    2. If the script fails or produces garbage, retry with a more specific prompt.
    3. If coding fails, use the small model for a direct answer.
    """
    
    def run_code(code):
        """Helper to clean and run code."""
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0]
        elif "```" in code:
            code = code.split("```")[1].split("```")[0]
        code = code.strip()
        res = env.python(code)
        if res["stderr"]:
            return None, res["stderr"]
        return res["stdout"].strip(), None

    # Strategy 1: Python Scripting (Best for math, probability, logic, counting)
    # We ask for a script that prints ONLY the answer.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script should use the standard library to perform calculations, "
        "simulations, or logical reasoning. "
        "The script MUST print ONLY the final answer as its last line of output. "
        "Do not include any explanations or extra text in the stdout."
    )
    
    # Attempt 1
    code_resp = env.small(prompt, temperature=0.0)
    stdout, err = run_code(code_resp)
    
    # Attempt 2: If failed, try to force a cleaner code block
    if stdout is None or len(stdout) == 0:
        retry_prompt = (
            f"Task: {task}\n\n"
            "Provide only the Python code to solve this. No markdown, no explanation. "
            "The code should print the answer."
        )
        code_resp = env.small(retry_prompt, temperature=0.0)
        stdout, err = run_code(code_resp)

    if stdout:
        # Clean up potential multiple lines or extra text from small model's print
        # Usually, the last non-empty line is the intended answer
        lines = [l.strip() for l in stdout.split('\n') if l.strip()]
        if lines:
            return lines[-1]

    # Strategy 2: Direct Answer (Best for simple linguistics, relationship, or if code failed)
    # We try a few variations to get a clean answer.
    direct_prompts = [
        f"Task: {task}\n\nAnswer the task directly. Provide only the final answer, nothing else.",
        f"Task: {task}\n\nWhat is the answer? Reply with ONLY the result (e.g., the number, the word, or the string). No sentences."
    ]
    
    for p in direct_prompts:
        ans = env.small(p, temperature=0.0).strip()
        # Heuristic: if the answer is very long, it's probably not the direct answer
        if len(ans) < 100:
            # Try to strip common prefixes like "The answer is..."
            for prefix in ["The answer is ", "Answer: ", "Result: "]:
                if ans.startswith(prefix):
                    ans = ans[len(prefix):]
            return ans

    return "Error: Could not solve"

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI developer. You are improving a self-improving agent.\n"
        "The current agent failed several tasks. Analyze why and improve the `solve` method.\n\n"
        "Common failure modes:\n"
        "1. Math/Logic: The small model failed to write working code or the code was incorrect.\n"
        "2. Formatting: The small model provided extra text (e.g., 'The answer is 5') instead of just '5'.\n"
        "3. Logic: The small model's direct answer was wrong (it needs better code-based reasoning).\n"
        "4. Extraction: The code extraction logic might be fragile.\n\n"
        "Improve the `solve` function to be more robust in extracting code, handling errors, "
        "and ensuring the final output is exactly what is expected (no extra text).\n"
        "Improve the `improve` function to better analyze failures.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "REPORT:\n" + str(report) + "\n"
        "FAILED TASKS:\n" + cases + "\n\n"
        "Return the complete updated file in a single ```python block."
    )
    
    # Use the big model to generate the new version
    new_source = env.big(prompt, temperature=0.7)
    return extract(new_source)

