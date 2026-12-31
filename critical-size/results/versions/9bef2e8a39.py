
"""Version 2. Improved solve() with robust error recovery, multi-step reasoning, and string manipulation support."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback for different markdown styles
        if "```python" in reply:
            parts = reply.split("```python")[1:]
        else:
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
    Answer one task by generating and running Python code.
    Uses a multi-stage approach:
    1. Attempt to write a Python script that handles the logic.
    2. If that fails, attempt a 'Chain of Thought' approach via the small model.
    3. If that fails, try a direct answer attempt.
    """
    
    def try_python(prompt_template):
        try:
            resp = env.small(prompt_template)
            code = extract(resp)
            result = env.python(code)
            if not result["stderr"] and result["stdout"].strip():
                # Clean up common extra characters from stdout
                return result["stdout"].strip().split('\n')[0]
        except Exception:
            pass
        return None

    # STAGE 1: Pure Python Execution
    # We ask the model to write a script that performs the calculation/logic and prints the result.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must print the final answer to stdout. "
        "If the task involves text manipulation, use string methods. If it involves math, use arithmetic. "
        "Ensure the output is exactly the answer requested. "
        "Only output the Python code inside a " + FENCE + "python block."
    )
    
    answer = try_python(python_prompt)
    if answer:
        return answer

    # STAGE 2: Reasoning + Python (CoT)
    # If the model failed to write a single script, it might need to think step-by-step.
    # We simulate this by asking for a script that includes comments explaining the logic.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step using Python. "
        "Write a script where you first define variables for the inputs, then perform the steps, "
        "and finally print the result. "
        "Example for 'Reverse: a, b': print([x.strip() for x in 'a, b'.split(',')][::-1])\n"
        "Only output the Python code inside a " + FENCE + "python block."
    )
    answer = try_python(reasoning_prompt)
    if answer:
        return answer

    # STAGE 3: Small Model direct reasoning (last ditch effort for non-code tasks)
    # Some tasks (like Caesar ciphers) are easier for the model to 'think' through than to script.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve the task. Think step-by-step. "
        "After your reasoning, provide the final answer on a new line starting with 'ANSWER: '"
    )
    resp = env.small(cot_prompt)
    if "ANSWER:" in resp:
        return resp.split("ANSWER:")[-1].strip()

    # STAGE 4: Final fallback - Direct answer
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The goal is to maximize the 'solve' function's success rate across diverse tasks (math, logic, text, code).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nANALYSIS:\n"
        "1. The model failed on math (bit depth/hex/arithmetic).\n"
        "2. The model failed on text manipulation (Caesar cipher/reversing lists).\n"
        "3. The model failed on case sensitivity and formatting.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Improve the Python generation prompt to be more robust for string operations and complex math.\n"
        "- Ensure the 'extract' function is resilient to different markdown styles.\n"
        "- Add a logic where if the small model's code fails, we try a different prompt strategy.\n"
        "- Improve the fallback mechanism to handle cases where the model provides extra text.\n"
        "- For text tasks, suggest using Python's string/re modules in the prompt.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improvement
    improved_code = env.big(prompt)
    return extract(improved_code)
