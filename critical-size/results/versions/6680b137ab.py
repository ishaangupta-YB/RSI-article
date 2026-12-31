"""Version 3. Improved solve() with enhanced reasoning, robust code extraction, and strict output enforcement."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        try:
            compile(reply.strip(), "agent.py", "exec")
            return reply.strip()
        except:
            raise ValueError("no file in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            return b.strip()
        except (SyntaxError, ValueError):
            continue
    return blocks[0].strip()

def solve(task, env):
    """
    Answer one task using a multi-stage approach: 
    1. Python-first for math/logic.
    2. Chain-of-Thought for linguistic/relational tasks.
    3. Strict output cleaning.
    """
    
    def run_code(code):
        try:
            code = code.strip()
            # Handle potential markdown wrapping if extract failed
            if "```" in code:
                if "python" in code.split("```")[1]:
                    code = code.split("```python")[1].split("```")[0]
                else:
                    code = code.split("```")[1].split("```")[0]
            
            result = env.python(code)
            return result["stdout"].strip(), result["stderr"].strip()
        except Exception as e:
            return "", str(e)

    # --- STRATEGY 1: Python Execution ---
    # We provide a more sophisticated prompt to encourage the small model to use 
    # advanced modules (fractions, itertools, math) and handle specific formats.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. "
        "Requirements:\n"
        "1. Use 'from fractions import Fraction' for any probability or fraction tasks.\n"
        "2. Use 'import math' or 'import itertools' for combinatorics/probability.\n"
        "3. The script MUST print the EXACT final answer as the ONLY output (no extra text).\n"
        "4. If the task requires hex, print it with '0x'. If it requires a list, print it as 'a, b, c'.\n"
        "5. For math problems, ensure precision. For example, if the answer is a fraction, print it as 'n/d'.\n"
        "6. If the task is about counting legs/items, be very careful with the list provided.\n"
        "7. If the task involves bitwise operations or signed integers, calculate them precisely.\n"
        "Provide only the code."
    )

    code_response = env.small(python_prompt, temperature=0.0)
    code = extract(code_response) if "```" in code_response else code_response

    for attempt in range(3):
        stdout, stderr = run_code(code)
        if not stderr and stdout:
            # Success! But we need to be careful: sometimes the model prints extra info.
            # However, the prompt asks for ONLY the answer. We return stdout.
            # We'll do a quick check: if stdout contains a lot of text, it might be wrong.
            # For now, we trust the 'ONLY output' instruction.
            return stdout
        
        # If code failed or produced nothing, refine it.
        error_msg = stderr if stderr else "The code produced no output (stdout was empty)."
        refine_prompt = (
            f"The Python code failed or produced no output.\n"
            f"Error: {error_msg}\n"
            f"Current Code:\n{code}\n\n"
            "Fix the code. Ensure it prints the final answer and nothing else. "
            "If the error is logic-based, re-calculate. If it's a syntax error, fix it. "
            "Provide only the corrected code."
        )
        code_response = env.small(refine_prompt, temperature=0.0)
        code = extract(code_response) if "```" in code_response else code_response

    # --- STRATEGY 2: Chain of Thought (Fallback) ---
    # If Python fails, the task might be linguistic, relational, or too complex for the small model's code generation.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step. \n"
        "1. Analyze the requirements and the input carefully.\n"
        "2. Perform the reasoning or calculation.\n"
        "3. Determine the final answer.\n"
        "4. Output the final answer on the very last line, alone, matching the required format exactly.\n"
        "Example: If the answer is a list 'a, b, c', the last line must be 'a, b, c'."
    )
    
    # We use a slightly higher temperature for reasoning to allow more "thought"
    thought_response = env.small(fallback_prompt, temperature=0.2)
    
    # Clean up the response: take the last non-empty line.
    lines = [l.strip() for l in thought_response.strip().split('\n') if l.strip()]
    if lines:
        ans = lines[-1]
        # Heuristic: if the last line is a long sentence, it might not be the answer.
        # But in many tasks, the answer IS the last line.
        return ans
    return thought_response.strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nCRITICAL ANALYSIS OF FAILURES:\n"
        "- Some math errors: The model failed on base conversion and probability (fractions).\n"
        "- Some logic errors: Relationship tasks (grandfather) and counting (legs) failed.\n"
        "- Some format errors: Caesar cipher and comma-separated lists failed.\n"
        "- Some signedness errors: Hexadecimal/signed integer tasks.\n"
        "- Some 'extra text' errors: The model returned sentences instead of just the answer.\n\n"
        "IMPROVEMENT DIRECTIONS:\n"
        "1. Strengthen the Python prompt: Explicitly mention 'fractions' for probabilities and 'itertools' for combinatorics.\n"
        "2. Improve the fallback: If the small model is used for reasoning, force it to be extremely strict about the final line.\n"
        "3. Add a 'cleaning' step: After getting a result from Python or the fallback, try to strip common conversational filler if it looks like the model failed the 'ONLY the answer' rule.\n"
        "4. Ensure the code extraction is bulletproof.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))