
"""Version 2. Improved solve() with robust code extraction, multi-step reasoning, and self-correction."""

FENCE = "`" * 3

def extract_code(text):
    """Robustly extract Python code from a string."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    elif "```" in text:
        return text.split("```")[1].split("```")[0].strip()
    return text.strip()

def solve(task, env):
    """
    Answer one task using a multi-stage approach:
    1. Generate a Python script to solve the problem.
    2. Execute the script and verify the output.
    3. If failed, use the error/output to refine the script.
    4. If Python fails, attempt a direct reasoning approach.
    """
    
    # Strategy 1: Python-centric approach
    # We instruct the small model to be extremely careful about the output format.
    python_prompt = (
        "Solve this task by writing a Python script. "
        "The script must calculate the answer and print ONLY the final answer to stdout. "
        "No explanations, no extra text. If the answer is a fraction, print it as 'a/b'. "
        "If the answer is a hex value, include the '0x' prefix if requested. "
        "If the answer is a list, follow the requested format exactly.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON SCRIPT:"
    )

    for attempt in range(2):  # Up to 2 attempts at generating/fixing code
        response = env.small(python_prompt, temperature=0.0)
        code = extract_code(response)
        
        # Basic validation: ensure it looks like code
        if not any(kw in code for kw in ["print", "import", "def", "=", "+", "-", "*", "/"]):
            # If it's not code, it might be a direct answer; we'll handle it in Strategy 2
            break

        try:
            res = env.python(code)
            if res["stderr"] == "":
                ans = res["stdout"].strip()
                # Remove trailing quotes or extra whitespace from stdout
                ans = ans.strip("'\"")
                if ans:
                    return ans
            else:
                # If there's an error, use it to refine the prompt
                python_prompt = (
                    "Your previous Python script failed with an error. "
                    "Fix the script to solve the task correctly. "
                    "The script must print ONLY the final answer.\n\n"
                    "ERROR: " + res["stderr"] + "\n"
                    "TASK: " + task + "\n\n"
                    "CORRECTED PYTHON SCRIPT:"
                )
        except Exception as e:
            python_prompt = f"The script failed with error: {str(e)}. Try again. TASK: {task}"

    # Strategy 2: Direct reasoning / Final fallback
    # If Python fails or isn't suitable, ask for the answer directly.
    # We use a more structured prompt to encourage better reasoning.
    direct_prompt = (
        "Solve the following task. Think step-by-step internally, "
        "but provide ONLY the final answer in your response.\n\n"
        "TASK: " + task + "\n\n"
        "FINAL ANSWER:"
    )
    
    # One last attempt with a very simple prompt
    response = env.small(direct_prompt, temperature=0.0)
    ans = response.strip().strip("'\"")
    
    # If the response is too long (looks like an explanation), try to extract the last line
    if len(ans) > 200:
        lines = ans.split('\n')
        ans = lines[-1].strip().strip("'\"")

    return ans


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function. Current weaknesses:\n"
        "1. Extraction: The code extraction might be fragile.\n"
        "2. Logic: The small model struggles with complex logic (e.g., Caesar cipher, social logic, probability).\n"
        "3. Formatting: The small model often includes conversational filler or incorrect formats (e.g., decimals instead of fractions).\n"
        "4. Robustness: The Python execution loop needs to handle errors and use them to self-correct.\n\n"
        "Strategy ideas:\n"
        "- Improve the regex/parsing of the small model's response.\n"
        "- Use a more aggressive 'retry' loop with error feedback.\n"
        "- For math/logic, explicitly tell the small model to write code that checks its own work.\n"
        "- If the task is about text (like Caesar cipher), write a Python script that performs the decryption.\n"
        "- If the task is about probability, write a script that uses simulation or exact math.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improved source
    improved_source_raw = env.big(prompt)
    return extract_code(improved_source_raw)

