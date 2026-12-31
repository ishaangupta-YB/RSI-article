
"""Version 2. Improved solve() with a robust multi-stage execution loop, 
enhanced prompt engineering for small model, and better error handling."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback if the model doesn't use the fence correctly
        import re
        code_blocks = re.findall(r"```python\n(.*?)\n```", reply, re.DOTALL)
        if code_blocks:
            return code_blocks[0]
        return reply
    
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
    A robust solver that attempts to solve tasks by:
    1. Generating and running Python code for logic/math/conversions.
    2. Using a "Chain of Thought" approach via the small model if code fails.
    3. Final attempt at a direct answer.
    """

    # Stage 1: Try to solve via Python script (Best for Math, Logic, Base conversion, Probability)
    # We provide a template to ensure the small model knows how to output the result.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must use the standard library. "
        "At the end, print the exact final answer string. "
        "Example: if the answer is 7, print(7). If it is 'husband', print('husband').\n"
        "Do not include any explanations or markdown in the script. Just the code."
    )
    
    script_reply = env.small(code_prompt, temperature=0.0)
    code = ""
    
    # Robust code extraction
    if "```python" in script_reply:
        code = script_reply.split("```python")[1].split("```")[0].strip()
    elif "```" in script_reply:
        code = script_reply.split("```")[1].split("```")[0].strip()
    else:
        code = script_reply.strip()

    if code:
        # Clean up common LLM mistakes in code blocks
        if code.startswith("python"): code = code[6:].strip()
        
        try:
            result = env.python(code)
            if result["stderr"] == "":
                stdout = result["stdout"].strip()
                if stdout:
                    return stdout
            # If stderr exists, we might have a logic error or syntax error. 
            # We'll fall through to Stage 2.
        except Exception:
            pass

    # Stage 2: Chain of Thought / Reasoning (Best for Caesar Ciphers, Word problems, Riddles)
    # If code failed, the task might be linguistic or require reasoning the small model can't code easily.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Think step by step. First, analyze the task. "
        "Then, provide the final answer clearly on a new line starting with 'ANSWER: '."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    if "ANSWER:" in reasoning_reply:
        # Extract everything after 'ANSWER:'
        parts = reasoning_reply.split("ANSWER:")
        return parts[-1].strip()

    # Stage 3: Direct Fallback (Last ditch effort)
    fallback_prompt = f"Task: {task}\nProvide only the final answer."
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Analyze failures and upgrade the agent's reasoning or execution capabilities."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Construct a detailed failure context
    error_context = ""
    for r in wrong:
        error_context += f"\n- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer improving a self-improving agent.\n"
        "The current agent's 'solve' function uses a Python-execution-first approach.\n"
        "It failed on several tasks. Analyze the failures and improve the 'solve' logic.\n\n"
        "Common failure modes observed:\n"
        "1. Code generation errors: The small model might write bad code or non-executable text.\n"
        "2. Logic errors: The small model's code might be logically incorrect (e.g., wrong math formula).\n"
        "3. Extraction errors: The agent failed to find the answer in the output.\n"
        "4. Linguistic tasks: Tasks like Caesar ciphers or word reversals might be better handled via reasoning rather than code, or require specific code patterns.\n\n"
        "Improvement strategies:\n"
        "- Make code extraction more robust (regex, multiple attempts).\n"
        "- Improve the prompt sent to 'env.small' to encourage better Python code (e.g., handling edge cases).\n"
        "- Implement a retry loop: if code fails, try a different prompt or a reasoning-based prompt.\n"
        "- For math/probability, ensure the code uses precise methods (e.g., using fractions or decimal).\n"
        "- For text manipulation, ensure the code handles strings/lists correctly.\n\n"
        "Current Source:\n" + source + "\n\n"
        "Failures:\n" + error_context + "\n\n"
        "Return the complete improved source code in a single ```python block."
    )

    # Use the big model to generate the new version
    improved_code_raw = env.big(prompt, temperature=0.7)
    return extract(improved_code_raw)
