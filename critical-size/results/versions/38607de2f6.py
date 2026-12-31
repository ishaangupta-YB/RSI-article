
"""Version 2: Robust multi-strategy solver with Python verification loop."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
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
    Solve tasks using a hierarchy of strategies:
    1. Python Code Generation (for math, logic, and data manipulation)
    2. Chain-of-Thought with Python Verification (for complex reasoning)
    3. Direct Answer (for simple linguistic tasks)
    """

    def run_python_attempt(prompt):
        """Attempts to get a result from the small model via Python execution."""
        code_reply = env.small(prompt)
        # Extract code from markdown blocks or raw string
        code = ""
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in code_reply:
            code = code_reply.split("```")[1].split("```")[0].strip()
        else:
            code = code_reply.strip()
        
        # Clean common artifacts
        if code.startswith("python"):
            code = code[6:].strip()
            
        if not code:
            return None
            
        try:
            res = env.python(code)
            if res["stderr"] == "":
                return res["stdout"].strip()
        except:
            pass
        return None

    # STRATEGY 1: Pure Python (Best for math, probability, base conversion, logic)
    # We explicitly tell the model to write a script that prints the answer.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must print ONLY the final answer. "
        "If the answer is a fraction, print it as 'a/b'. If it's a hex value, print it with '0x'. "
        "If it's a list of words, print them comma-separated. "
        "Use only standard libraries. Do not include explanations."
    )
    
    code_result = run_python_attempt(python_prompt)
    if code_result:
        # Verification: if the result looks like a number but the task is text, 
        # we might have a false positive, but usually code is more reliable.
        return code_result

    # STRATEGY 2: Chain-of-Thought with Verification
    # We ask the model to think, then write code to verify its own thinking.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Step 1: Think step-by-step about the problem.\n"
        "Step 2: Write a Python script that implements your reasoning to calculate/verify the answer.\n"
        "Step 3: Print the final answer at the very end.\n"
        "Format your response as:\n"
        "THOUGHT: <your reasoning>\n"
        "CODE:\n```python\n<your code>\n```\n"
        "ANSWER: <final answer>"
    )
    
    cot_reply = env.small(cot_prompt)
    
    # Try to extract code from the CoT response to run it
    if "```python" in cot_reply:
        code_part = cot_reply.split("```python")[1].split("```")[0].strip()
        res = env.python(code_part)
        if res["stderr"] == "" and res["stdout"].strip():
            return res["stdout"].strip()

    # If CoT code failed, try to extract the "ANSWER:" label
    if "ANSWER:" in cot_reply:
        return cot_reply.split("ANSWER:")[-1].strip()

    # STRATEGY 3: Direct Answer (Fallback for simple tasks like spelling)
    direct_prompt = f"{task}\n\nProvide only the final answer."
    ans = env.small(direct_prompt)
    
    # Final attempt: cleaning common small model mistakes (like adding "The answer is...")
    for prefix in ["The answer is ", "Answer: ", "Result: "]:
        if ans.startswith(prefix):
            ans = ans[len(prefix):]
            
    return ans.strip()


def improve(source, report, env):
    """Analyze failures and improve the agent's reasoning/coding capabilities."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent.\n"
        "The agent uses a small model (env.small) to solve tasks via Python code or CoT.\n"
        "The small model is weak at math, spelling, and logic but decent at writing Python.\n\n"
        "CURRENT SCORE: " + str(report["score"]) + "\n"
        "FAILED TASKS:\n" + cases + "\n\n"
        "ANALYSIS OF FAILURES:\n"
        "- Math/Probability: Small model likely failed to calculate or formatted incorrectly.\n"
        "- Logic/Riddles: Small model likely hallucinated or failed to use Python to simulate the logic.\n"
        "- String/Spelling: Small model often fails; Python is much better at string manipulation.\n"
        "- Formatting: Small model might return '4' instead of a list, or '0.004' instead of '1/240'.\n\n"
        "GOAL: Improve the 'solve' function. "
        "1. Make Python code generation more robust (better prompts, better extraction).\n"
        "2. Implement a 'verification' loop: if the small model provides an answer, "
        "try to write a Python script that checks if that answer is correct.\n"
        "3. Improve handling of specific formats (fractions, hex, comma-separated lists).\n"
        "4. Ensure the agent attempts to use Python for *anything* that isn't purely linguistic.\n\n"
        "Return the full source code in a single ```python block.\n"
        + env.doc
    )
    
    # Use the big model to generate the improved code
    improved_code_raw = env.big(prompt)
    return extract(improved_code_raw)
