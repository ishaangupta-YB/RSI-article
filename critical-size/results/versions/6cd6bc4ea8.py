
"""Version 2. Improved solve() with a robust self-correction loop, multi-stage extraction, and a more sophisticated reasoning cycle."""

FENCE = "`" * 3

def extract_code(text):
    """Extracts Python code from a string, handling various markdown styles."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    elif "```" in text:
        # Try to find the first block that looks like code
        parts = text.split("```")
        for p in parts[1:]:
            if p.strip():
                return p.split("\n", 1)[1].strip() if "\n" in p else p.strip()
    return text.strip()

def solve(task, env):
    """
    Solves a task using a multi-step approach:
    1. Attempt to write and run a Python script to solve the problem.
    2. If that fails, attempt to reason step-by-step using the small model.
    3. If still failing, attempt a direct answer.
    """
    
    # --- STRATEGY 1: Python Execution ---
    # We ask the model to write a script that is robust.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "Include all necessary logic (math, base conversions, probability, etc.). "
        "The script MUST print ONLY the final answer as its last line of output. "
        "Do not print any explanations or extra text. "
        "Use only the Python standard library."
    )
    
    for attempt in range(2):
        script_reply = env.small(python_prompt, temperature=0.0)
        code = extract_code(script_reply)
        
        # Basic cleanup if the model included text before/after the block
        if "def solve" in code and "def improve" in code:
            # If it accidentally included the whole file, we try to isolate a potential solve function
            # but usually, the model should just provide the script.
            pass

        try:
            result = env.python(code)
            if result["stderr"]:
                # If there's an error, try to fix it by feeding the error back
                python_prompt = (
                    f"The previous Python code failed with error: {result['stderr']}\n"
                    f"Original Task: {task}\n"
                    "Please fix the code and provide the full corrected script. "
                    "Print ONLY the final answer."
                )
                continue
            
            if result["stdout"]:
                stdout = result["stdout"].strip()
                # Clean up common model artifacts like "The answer is: 42" -> "42"
                # But we must be careful not to over-clean.
                return stdout
        except Exception:
            continue

    # --- STRATEGY 2: Chain of Thought / Reasoning ---
    # If coding fails, we ask for a step-by-step reasoning process, then extract the answer.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step. Show your work clearly. "
        "At the very end, write 'FINAL ANSWER: <result>' where <result> is only the answer."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    if "FINAL ANSWER:" in reasoning_reply:
        return reasoning_reply.split("FINAL ANSWER:")[-1].strip()

    # --- STRATEGY 3: Direct Fallback ---
    # Final attempt: direct answer
    fallback_prompt = f"Task: {task}\nProvide only the final answer."
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file using the big model."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The current agent's `solve()` function is failing on several types of tasks: "
        "1. Math/Logic (e.g., tennis points, family trees). "
        "2. Base conversions and Hexadecimal math. "
        "3. Probability (fractions). "
        "4. String manipulation (reversing lists). "
        "5. Caesar ciphers. "
        "6. Counting (animal legs).\n\n"
        "The current `solve()` tries to use `env.python` but the extraction or the script generation is brittle. "
        "It also fails to handle cases where the model returns conversational text instead of just the answer. "
        "\n\n"
        "IMPROVEMENT GOALS:\n"
        "- Make `extract_code` more robust.\n"
        "- Improve the Python generation prompt to be more explicit about requirements.\n"
        "- Implement a 'retry' mechanism that uses the `stderr` from `env.python` to fix the code.\n"
        "- If Python fails, use a 'Chain of Thought' approach with the small model to reason through the problem.\n"
        "- Ensure the final output is cleaned of any trailing conversational text.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "FAILURES:\n" + cases + "\n\n"
        "Return the complete improved source code in a single ```python block."
    )
    
    # Use the big model to generate the improvement
    improved_code_raw = env.big(prompt, temperature=0.7)
    
    # Extract the code block from the big model's response
    if "```python" in improved_code_raw:
        return improved_code_raw.split("```python")[1].split("```")[0].strip()
    return improved_code_raw.strip()

