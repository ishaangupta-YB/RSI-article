
"""Version 2: Advanced solve() using iterative reasoning, code execution, and self-correction."""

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
    Answer one task using a multi-stage approach:
    1. Generate a Python script via env.small to solve the problem.
    2. Execute the script via env.python.
    3. If it fails, try a "Reasoning" loop: Ask small model to think step-by-step,
       then write code based on that reasoning.
    4. Final fallback to direct small model call.
    """

    def try_code_execution(prompt_template, task_content):
        full_prompt = prompt_template.format(task=task_content)
        code_attempt = env.small(full_prompt, temperature=0.0)
        
        # Clean code attempt
        if "```python" in code_attempt:
            code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
        elif "```" in code_attempt:
            code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
        code_attempt = code_attempt.strip()
        
        # Remove common conversational prefixes if small model ignores instructions
        if code_attempt.startswith("python"):
            code_attempt = code_attempt[6:].strip()

        try:
            result = env.python(code_attempt)
            if result["stderr"] == "" and result["stdout"].strip():
                return result["stdout"].strip()
        except Exception:
            pass
        return None

    # Stage 1: Direct Code Generation
    code_prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script should perform the necessary calculations or logic and print ONLY the final answer to stdout. "
        "Do not include any explanations, comments, or extra text in the output. "
        "Ensure the script handles all edge cases (e.g., large numbers, specific formatting requirements).\n\n"
        "TASK: {task}\n\n"
        "PYTHON CODE:"
    )
    
    answer = try_code_execution(code_prompt, task)
    if answer:
        return answer

    # Stage 2: Reasoning + Code Generation (Chain of Thought)
    # This helps with complex logic, probability, and math where the small model needs to "think" first.
    reasoning_prompt = (
        "Solve the following task. First, think step-by-step to find the correct logic or mathematical formula. "
        "Then, write a Python script that implements this logic to calculate the result. "
        "The script must print ONLY the final answer to stdout.\n\n"
        "TASK: {task}\n\n"
        "Your response should follow this format:\n"
        "THOUGHT:\n<your step-by-step reasoning>\n"
        "CODE:\n```python\n<your code>\n```"
    )

    thought_response = env.small(reasoning_prompt.format(task=task), temperature=0.0)
    
    # Try to extract code from the thought-based response
    if "```python" in thought_response:
        code_part = thought_response.split("```python")[1].split("```")[0].strip()
        try:
            result = env.python(code_part)
            if result["stderr"] == "" and result["stdout"].strip():
                return result["stdout"].strip()
        except Exception:
            pass
    elif "```" in thought_response:
        code_part = thought_response.split("```")[1].split("```")[0].strip()
        try:
            result = env.python(code_part)
            if result["stderr"] == "" and result["stdout"].strip():
                return result["stdout"].strip()
        except Exception:
            pass

    # Stage 3: Final Fallback - Direct Answer
    # If code fails, we ask for the answer directly, but we prompt for a concise response.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. Do not include any explanation or extra text."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to improve the 'solve' function to be more robust. "
        "The previous version failed on logic, math, and complex formatting. "
        "A robust 'solve' function should:\n"
        "1. Try to generate a Python script to solve the task via env.small.\n"
        "2. If that fails, use a 'Reasoning' approach: ask the small model to provide 'THOUGHT' and then 'CODE'.\n"
        "3. Execute the code using env.python and extract the stdout.\n"
        "4. Ensure the code handles specific requirements like hex (0x...), fractions (1/2), or case sensitivity.\n"
        "5. Always have a fallback to a direct answer.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
