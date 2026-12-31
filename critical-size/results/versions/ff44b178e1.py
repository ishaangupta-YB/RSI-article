
"""Version 2: Robust solve() using iterative code generation, verification, and fallback strategies."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for cases where the model might not use the exact fence
        import re
        blocks = re.findall(r"```python\n(.*?)\n```", reply, re.DOTALL)
        if not blocks: return reply
        return blocks[0]
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
        except (SyntaxError, ValueError): continue
    return blocks[0]


def solve(task, env):
    """
    Answer one task using an iterative code-execution strategy.
    1. Generate a Python script to solve the task.
    2. Execute the script.
    3. If execution fails or output looks suspicious, retry with a more detailed prompt.
    4. If all code attempts fail, fallback to direct small model answering.
    """

    # Strategy 1: Code Execution
    # We try up to 2 times to generate correct code.
    for attempt in range(2):
        prompt = (
            "You are an expert Python programmer. Solve the following task by writing a complete Python script. "
            "The script must be self-contained and print ONLY the final answer to stdout. "
            "Do not include any explanations, markdown, or extra text in the output. "
            "If the answer is a number, print it. If it is a string, print it. "
            "For math/probability, use high precision. For base conversions, ensure correct formatting.\n\n"
            "TASK: " + task + "\n\n"
            "PYTHON CODE:"
        )
        
        code_attempt = env.small(prompt, temperature=0.0)
        
        # Clean code attempt
        if "```python" in code_attempt:
            code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
        elif "```" in code_attempt:
            code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
        code_attempt = code_attempt.strip()

        try:
            # Run the code
            result = env.python(code_attempt)
            
            # Check if we got a valid stdout
            if result["stderr"] == "" and result["stdout"].strip():
                ans = result["stdout"].strip()
                
                # Basic heuristic: if the code printed something extremely long or an error 
                # hidden in stdout, we might want to reconsider, but usually, we take it.
                if len(ans) < 500:
                    return ans
        except Exception:
            continue

    # Strategy 2: Direct Small Model Call (Fallback)
    # If code fails, we try to prompt the small model more carefully to act as a solver.
    fallback_prompts = [
        f"{task}\n\nProvide only the final answer.",
        f"Solve this: {task}\n\nAnswer with only the result, no explanation."
    ]
    
    for fp in fallback_prompts:
        ans = env.small(fp, temperature=0.0).strip()
        # Clean markdown if the small model ignored instructions
        if "```" in ans:
            ans = ans.split("```")[1].replace("python", "").strip()
        if ans:
            return ans

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Your goal is to improve the 'solve' function to handle a wider variety of tasks, "
        "especially math, logic, base conversions, and probability, by using the 'env.python' tool effectively.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "ANALYSIS OF FAILURES:\n"
        "- Math/Probability: The small model failed to calculate correctly (e.g., coin flips, dice). Use env.python for simulation or exact math.\n"
        "- Logic/Relationships: The small model hallucinated relationships. Use env.python to model the entities/relationships if possible.\n"
        "- String/Cipher: The small model failed to decrypt. Use env.python to iterate through shifts or logic.\n"
        "- Formatting: The model failed to provide the exact expected format (e.g., hex, fractions, comma-separated lists). Ensure the Python script handles formatting (e.g., '0x{:x}'.format(val) or 'print(f\"{num:g}\")').\n\n"
        "IMPROVEMENT PLAN:\n"
        "1. Improve the prompt to the small model to be more explicit about 'ONLY the final answer'.\n"
        "2. Implement a retry mechanism in the solve() function if the first code attempt fails.\n"
        "3. Use more robust cleaning of the code block (regex or better splitting).\n"
        "4. Add a fallback that is even more restrictive to prevent the small model from talking too much.\n"
        "5. Ensure the script handles edge cases like probability fractions or hex values by instructing the model to use specific Python formatting.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
