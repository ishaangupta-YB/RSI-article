
"""Version 2. Improved solve() with a multi-stage verification loop, 
robust code extraction, and specialized handling for different task types."""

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
    A robust solver that attempts three strategies:
    1. Python execution (for math, logic, code, and complex conversions).
    2. Direct small model response (for simple reasoning/text).
    3. A 'Chain of Thought' approach via Python to force the small model to think.
    """

    def run_code(code):
        """Helper to clean and run code."""
        # Clean markdown if present
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0]
        elif "```" in code:
            code = code.split("```")[1].split("```")[0]
        code = code.strip()
        try:
            res = env.python(code)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # --- STRATEGY 1: The Python Scripting Approach ---
    # We ask the model to write a script that solves the task and prints the answer.
    # We include specific instructions for common failure modes (math, base conversion, etc.)
    script_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "Requirements:\n"
        "1. Use the math and itertools libraries if needed.\n"
        "2. For math/probability, calculate the exact value.\n"
        "3. For base conversions, use integer math.\n"
        "4. For logic/relationships, use simple classes or dictionaries.\n"
        "5. For Caesar ciphers, iterate through shifts.\n"
        "6. IMPORTANT: The very last line of your output must be the final answer. "
        "Use 'print(answer)' where 'answer' is the final result.\n"
        "7. Do not print any other text or explanations.\n"
        "8. Use only standard library."
    )
    
    code_reply = env.small(script_prompt, temperature=0.0)
    stdout, stderr = run_code(code_reply)
    
    if stdout:
        # Some models print extra lines; we try to find the last non-empty line
        lines = [l for l in stdout.split('\n') if l.strip()]
        if lines:
            return lines[-1]

    # --- STRATEGY 2: The "Think in Python" Approach ---
    # If the script failed, the small model might be better at writing a "thought process" 
    # inside a Python script that prints the answer at the end.
    thought_prompt = (
        f"Task: {task}\n\n"
        "Solve this task by writing a Python script. "
        "Inside the script, use comments to explain your reasoning step-by-step. "
        "Then, calculate the final answer and print it. "
        "The output must contain the final answer as the last line."
    )
    code_reply = env.small(thought_prompt, temperature=0.0)
    stdout, stderr = run_code(code_reply)
    if stdout:
        lines = [l for l in stdout.split('\n') if l.strip()]
        if lines:
            return lines[-1]

    # --- STRATEGY 3: Direct Answer (Fallback) ---
    # For simple text tasks where code might be overkill or error-prone.
    direct_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. Do not include any explanation, "
        "no conversational filler, and no markdown. Just the answer."
    )
    direct_answer = env.small(direct_prompt, temperature=0.0).strip()
    
    # Clean up common conversational prefixes if the model failed the "only answer" instruction
    for prefix in ["Answer: ", "The answer is ", "Result: "]:
        if direct_answer.startswith(prefix):
            direct_answer = direct_answer[len(prefix):].strip()
            
    return direct_answer

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI developer improving an autonomous agent.\n"
        "The agent's current version is failing on several types of tasks:\n"
        "1. Logic/Relationship tasks (e.g., 'What is James to David?').\n"
        "2. Math/Probability tasks (e.g., coin flips, dice rolls).\n"
        "3. Base conversions (e.g., base-15 to base-6).\n"
        "4. String manipulation/Ciphers (e.g., Caesar cipher).\n"
        "5. Complex bitwise operations.\n"
        "6. Counting/Logic (e.g., animal legs, friends).\n\n"
        "The goal is to make solve() more robust by improving how it uses env.python.\n"
        "The current solve() fails because the small model's code might be slightly off, "
        "or the extraction logic is fragile, or the prompt doesn't guide the model to "
        "the correct mathematical approach (like using exact fractions or bitwise logic).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function to handle these cases. Focus on:\n"
        "- Better prompt engineering for the small model to ensure it writes valid, correct Python.\n"
        "- Robust parsing of the stdout from env.python.\n"
        "- A fallback mechanism that is smarter than just asking for a direct answer.\n"
        "- Handling edge cases like exact fractions or specific string formats.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))

