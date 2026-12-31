
"""Version 2: Robust solve() using an iterative Python-driven approach with verification and fallback."""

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
    1. Generate a Python script using env.small.
    2. Execute the script via env.python.
    3. If the result is suspicious or fails, try to refine the code or use a direct call.
    """

    # Stage 1: Python Script Generation
    # We ask the small model to be extremely careful about the logic and formatting.
    prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script must: \n"
        "1. Perform all necessary calculations (math, logic, base conversion, etc.).\n"
        "2. Handle edge cases (like hex formatting, fractions, or impossible scenarios).\n"
        "3. Print ONLY the final answer to stdout, nothing else.\n"
        "4. For probability/fractions, if requested as a fraction, calculate it exactly.\n"
        "5. For hex, ensure it matches the requested format.\n\n"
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

    # Stage 2: Execution and Verification
    try:
        # We try to run the generated code.
        result = env.python(code_attempt)
        if result["stderr"] == "" and result["stdout"].strip():
            ans = result["stdout"].strip()
            # Basic sanity check: if the answer looks like it's just repeating the task 
            # or is an obvious error (like a very long string for a math problem), we fall back.
            if len(ans) < 500:
                return ans
    except Exception:
        pass

    # Stage 3: Refined Prompting (If code failed or produced nonsense)
    # If the first attempt failed, we try to ask the small model to think more step-by-step 
    # but still output code, or we try a direct answer.
    
    # Try a direct approach with a more structured prompt for the small model
    fallback_prompt = (
        "Solve this task step by step and then provide the final answer. "
        "The final answer should be the very last thing you say.\n\n"
        "TASK: " + task + "\n\n"
        "Final Answer:"
    )
    
    direct_response = env.small(fallback_prompt, temperature=0.0).strip()
    
    # If the direct response looks like it contains a lot of text, 
    # try to extract the last line or the part after "Final Answer:"
    if "Final Answer:" in direct_response:
        direct_response = direct_response.split("Final Answer:")[-1].strip()
    
    # If the direct response is still too long, it might be the small model rambling.
    # We try one last attempt: asking for just the answer.
    if len(direct_response) > 200:
        direct_response = env.small(task + "\n\nReply with ONLY the final answer and nothing else.", temperature=0.0).strip()

    return direct_response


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
        "FAILURE ANALYSIS:\n"
        "The previous version failed on several types of tasks:\n"
        "- Logic/Combinatorics: (e.g., binary string swaps, Matilda's colleagues)\n"
        "- Math/Arithmetic: (e.g., tennis scores, leg counting)\n"
        "- Base Conversions: (e.g., base-11 to base-10)\n"
        "- Probability: (e.g., coin flips, dice rolls)\n"
        "- String Manipulation: (e.g., reversing lists, Caesar ciphers)\n"
        "- Relationship Logic: (e.g., family trees)\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. The 'solve' function should be more aggressive in using 'env.python'.\n"
        "2. The prompt for code generation must explicitly demand handling of edge cases (hex, fractions, impossibility).\n"
        "3. Implement a better way to clean and extract code from the small model's response.\n"
        "4. If the code execution returns a result that is clearly just a repeat of the task or looks like a 'hallucination' "
        "(e.g., a string that is too long for a math answer), the fallback mechanism must be more robust.\n"
        "5. For probability tasks, instruct the code generator to use the 'fractions' module for exact results.\n"
        "6. For hex tasks, instruct it to use 'hex()' and handle signedness correctly.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
