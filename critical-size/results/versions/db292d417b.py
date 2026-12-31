
"""Version 2. Improved solve() with a robust Python execution loop, error recovery, and multi-step reasoning via code generation."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")[1:]
        if not parts: raise ValueError("no file in the reply")
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
        for b in blocks:
            try:
                compile(b, "agent.py", "exec")
                if "def solve" in b and "def improve" in b: return b
            except: continue
            if "def solve" in b and "def improve" in b: return b
        return blocks[0]
    return reply

def solve(task, env):
    """
    Solves tasks by generating Python code to perform calculations.
    Uses a retry mechanism with increasing specificity to handle failures.
    """
    
    # Strategy 1: Generate a comprehensive Python script to solve the problem.
    # We ask for a script that handles the logic and prints the final answer.
    prompts = [
        (f"Task: {task}\n\nWrite a Python script to solve this task. "
         "Perform all calculations, simulations, or logic required. "
         "The script must print ONLY the final answer as the last line of output. "
         "Use only the standard library. Ensure the output format matches the expected answer exactly."),
        
        (f"Task: {task}\n\nWrite a Python script. Use a brute-force or combinatorial approach if needed. "
         "Print only the final answer."),
         
        (f"Task: {task}\n\nWrite a Python script to solve this. No explanation, just code. "
         "The script must print the answer.")
    ]

    for prompt in prompts:
        try:
            reply = env.small(prompt, temperature=0.0)
            # Extract code
            if "```python" in reply:
                code = reply.split("```python")[1].split("```")[0].strip()
            elif "```" in reply:
                code = reply.split("```")[1].split("```")[0].strip()
            else:
                code = reply.strip()
            
            # Clean up common LLM artifacts in code blocks
            if code.startswith("python"):
                code = code[6:].strip()
            
            result = env.python(code)
            
            if result["stderr"]:
                continue # Try next prompt if code fails
            
            if result["stdout"]:
                # Return the last line of stdout, cleaned
                lines = [l.strip() for l in result["stdout"].strip().split('\n') if l.strip()]
                if lines:
                    return lines[-1]
        except Exception:
            continue

    # Strategy 2: If coding fails, attempt a direct answer from the small model
    # as a last resort, but try to guide it toward the correct format.
    fallback_prompt = f"Task: {task}\n\nProvide only the final answer (e.g., a number, a fraction, or a hex value) without any explanation or extra text."
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file using the big model."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI developer. You are improving a self-improving agent.\n"
        "The agent's goal is to solve tasks using a small, weak model (env.small) and a Python interpreter (env.python).\n"
        "The current version (Version 1) failed on several types of tasks: math, probability, and hex bitwise operations.\n\n"
        "CRITICAL IMPROVEMENT AREAS:\n"
        "1. Robust Code Extraction: The current extraction might fail if the small model doesn't use markdown correctly.\n"
        "2. Probabilistic/Combinatorial Tasks: For tasks like dice rolls or coin flips, the code should use loops, itertools, or simulations.\n"
        "3. Math/Logic: The code should be precise. For hex tasks, ensure bitwise operations are handled correctly.\n"
        "4. Error Recovery: If the first script fails, the agent should try different prompting strategies.\n"
        "5. Formatting: Ensure the printed output matches the expected format (e.g., '0x...' for hex, '1/60' for fractions).\n\n"
        + env.doc + "\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE CASES:\n" + cases + "\n\n"
        "Write the improved source code in a single ```python block."
    )
    
    # Use the big model to generate the new source
    new_source = env.big(prompt, temperature=0.7)
    return extract(new_source)
