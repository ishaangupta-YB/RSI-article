
"""Version 3. Improved solve() with advanced task classification, multi-stage error correction, and robust output parsing."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    import re
    # Try to find code blocks
    blocks = re.findall(r"```(?:python)?\s*(.*?)\s*```", reply, re.DOTALL)
    if blocks:
        # If multiple blocks, look for the one containing the necessary functions
        for b in blocks:
            if "def solve" in b and "def improve" in b:
                return b
        return blocks[-1] # Default to last block
    
    # Fallback for cases where the model doesn't use the fence correctly
    if "def solve" in reply and "def improve" in reply:
        # Try to extract everything from def solve to the end
        start = reply.find("def solve")
        if start != -1:
            return reply[start:]
            
    raise ValueError("no file in the reply")


def solve(task, env):
    """
    Answer one task using a strategy-first approach:
    1. Classify the task (Math/Logic vs Text/Relation).
    2. If Math/Code-heavy: Use a multi-turn Python debugging loop.
    3. If Text/Relational: Use a reasoning-heavy small-model prompt.
    4. Final attempt: Direct small-model reasoning with extreme formatting constraints.
    """

    def clean_answer(text):
        """Clean common artifacts from model output."""
        t = text.strip()
        # Remove quotes if the model wrapped the answer
        if len(t) >= 2 and ((t[0] == '"' and t[-1] == '"') or (t[0] == "'" and t[-1] == "'")):
            t = t[1:-1].strip()
        return t

    def run_python_loop(task_description):
        """Attempts to solve via Python with up to 2 correction attempts."""
        current_error = None
        for attempt in range(3):
            if current_error:
                prompt = (
                    f"The previous Python code failed with error: {current_error}\n"
                    f"Task: {task_description}\n"
                    f"Fix the code. Ensure it prints ONLY the final answer and nothing else.\n"
                    f"Reply with ONLY the Python code inside a {FENCE}python block."
                )
            else:
                prompt = (
                    f"Solve this task by writing a Python script. The script must print ONLY the final answer. "
                    f"Use the math or itertools modules if needed. "
                    f"Task: {task_description}\n\n"
                    f"Reply with ONLY the Python code inside a {FENCE}python block."
                )

            response = env.small(prompt)
            try:
                code = extract(response)
                result = env.python(code)
                if result["stderr"] == "":
                    ans = clean_answer(result["stdout"])
                    if ans:
                        return True, ans
                    else:
                        current_error = "The script produced no output."
                else:
                    current_error = result["stderr"]
            except Exception as e:
                current_error = str(e)
            
            if attempt == 2:
                return False, f"Python loop failed: {current_error}"
        return False, "Unknown error"

    # --- Step 1: Heuristic Classification ---
    # Check if it looks like a math problem or requires calculation
    math_indicators = ['+', '-', '*', '/', '**', 'probability', 'how many', 'sum', 'calculate', '0x', 'hex']
    is_math = any(ind in task.lower() for ind in math_indicators)

    if is_math:
        # Try Python approach for math/logic
        success, result = run_python_loop(task)
        if success:
            return result
    else:
        # For relational/text tasks, sometimes Python is overkill or confusing for small models.
        # We try a direct reasoning prompt first if it's very short/relational.
        pass

    # --- Step 2: Direct Reasoning / Fallback ---
    # If Python failed or it's a text-heavy task, use the small model with high-precision instructions.
    # We use up to 2 calls here (one for reasoning, one for final answer extraction if needed).
    
    reasoning_prompt = (
        f"Task: {task}\n"
        f"Instructions: Solve this carefully. Step by step. "
        f"If it is a math problem, show your calculation. "
        f"If it is a relationship problem, identify all people involved. "
        f"Provide the final answer clearly at the end. "
        f"Format: 'Answer: <result>'"
    )
    
    response = env.small(reasoning_prompt)
    
    # Try to extract answer from "Answer: <result>"
    if "Answer:" in response:
        return clean_answer(response.split("Answer:")[-1])
    
    # If no "Answer:" tag, try to see if the model just gave the answer
    # This is a bit risky, so we check if the response is very short
    if len(response.strip().split()) < 10:
        return clean_answer(response)

    # Final fallback: just return the cleaned response
    return clean_answer(response)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\nDetailed Error Analysis:\n"
        for r in wrong:
            error_analysis += f"- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer. You are improving a self-improving agent.\n"
        "The agent's `solve` function uses `env.small` (weak, 3 calls max) and `env.python` (6 runs max).\n\n"
        "Current Issues observed in the report:\n"
        "- Math errors: The agent failed on hex calculations and probability.\n"
        "- Logic errors: Family relationship logic (e.g., 'how many sisters does Alice's brother have').\n"
        "- Formatting/Extraction errors: The agent returned 'Sebastian to Jessica' instead of 'husband'.\n"
        "- Output errors: The agent failed to parse the correct value from Python output.\n\n"
        "Strategies for improvement:\n"
        "1. Improve `clean_answer` to handle more cases (quotes, extra text, etc.).\n"
        "2. In `solve`, use a more sophisticated classification. For math, use a robust Python loop.\n"
        "3. For relational/text tasks, use a reasoning prompt that asks for 'Answer: <result>' to make extraction easier.\n"
        "4. For hex/math tasks, tell the small model specifically to use Python for precision.\n"
        "5. Ensure the Python prompt explicitly tells the model to print ONLY the value.\n\n"
        + env.doc
        + "\n\nCURRENT SOURCE:\n" + source
        + "\n\nREPORT:\n" + str(report)
        + "\n\nERROR ANALYSIS:\n" + error_analysis
        + "\n\nReturn the complete new file in one " + FENCE + "python code block."
    )
    
    new_source = env.big(prompt)
    return extract(new_source)
