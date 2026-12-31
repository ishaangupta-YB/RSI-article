
"""Version 1. Improved solve() with a Python-based reasoning loop and improved improve() logic."""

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
    """
    Answer one task. Uses a multi-step approach:
    1. Attempt to write a Python script to solve the problem.
    2. Run the script and check the output.
    3. If it fails, try to refine the script or use the small model to reason.
    """
    
    # Strategy 1: Try to solve using a Python script (best for math, logic, counting, and data)
    prompt_code = (
        f"Solve this task by writing a Python script that prints the final answer. "
        f"The answer should be just the result (e.g., a number or a fraction like 1/2). "
        f"Task: {task}\n\n"
        "Write only the Python code, no explanation."
    )
    
    code_attempt = env.small(prompt_code)
    
    # Clean the code attempt (remove markdown if present)
    if "```python" in code_attempt:
        code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
    elif "```" in code_attempt:
        code_attempt = code_attempt.split("```")[1].split("```")[0].strip()

    try:
        res = env.python(code_attempt)
        if res["stderr"] == "" and res["stdout"].strip():
            ans = res["stdout"].strip()
            # Basic validation: if it looks like a single line of output, it's likely the answer
            return ans
    except Exception:
        pass

    # Strategy 2: If Python fails or is unsuitable (like spelling), use the small model's reasoning
    # We give it a "Chain of Thought" prompt to improve accuracy.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Think step by step. First, analyze the problem. Second, perform the calculation or transformation. "
        "Third, provide the final answer. Respond with the final answer at the very end, "
        "preceded by 'Final Answer: '."
    )
    
    cot_reply = env.small(cot_prompt)
    if "Final Answer:" in cot_reply:
        return cot_reply.split("Final Answer:")[-1].strip()
    
    # Fallback: Just return the small model's response
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Construct a detailed error analysis for the big model
    error_analysis = ""
    for r in wrong:
        error_analysis += (
            f"TASK: {r['task']}\n"
            f"EXPECTED: {r['expected']}\n"
            f"GOT: {r['got']}\n"
            f"ERROR: {r.get('error', 'N/A')}\n\n"
        )

    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent's `solve` function is failing on certain tasks. "
        "Current `solve` uses a Python-scripting strategy and a CoT strategy.\n\n"
        "GOAL: Improve the `solve` function to be more robust across different domains: "
        "1. Math/Probability (requires precise Python code). "
        "2. Counting/Logic (requires careful Python simulation or code). "
        "3. String manipulation/Spelling (requires careful reasoning or Python). "
        "4. Complex reasoning (requires better prompt engineering for the small model).\n\n"
        "The `solve` function is limited to 3 calls to `env.small` and 6 calls to `env.python` per task.\n\n"
        "RULES:\n"
        "- Keep `solve(task, env)` and `improve(source, report, env)` signatures.\n"
        "- Use `env.small` for logic/code generation and `env.python` for execution.\n"
        "- Ensure `extract` and `FENCE` are preserved or updated correctly.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "REPORT:\n" + str(report) + "\n\n"
        "FAILED TASKS ANALYSIS:\n" + error_analysis + "\n"
        "Provide the improved source code in one ```python code block."
    )
    
    return extract(env.big(prompt))
