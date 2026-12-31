
"""Version 2. Improved solve() with a multi-stage reasoning loop, robust code extraction, and improved fallback mechanisms."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback: try to find any triple backtick block
        import re
        matches = re.findall(r"```(?:python)?\n(.*?)\n```", reply, re.DOTALL)
        if matches:
            for m in matches:
                try:
                    compile(m, "agent.py", "exec")
                    if "def solve" in m and "def improve" in m: return m
                except: continue
            return matches[0]
        raise ValueError("no file in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]

def solve(task, env):
    """
    A robust solver that uses a multi-stage approach:
    1. Python Code Generation (Primary for math/logic/coding).
    2. Direct Reasoning (For linguistic/social tasks).
    3. Format Correction (Ensuring output matches expectations).
    """
    
    # Stage 1: Attempt to solve via Python
    # We ask the model to think through the logic first, then write the code.
    python_prompt = (
        "Task: " + task + "\n\n"
        "To solve this, think step-by-step about the logic or math required. "
        "Then, write a Python script that computes the answer. "
        "The script must print the final answer and nothing else. "
        "If the answer is a fraction, print it as 'a/b'. If it's a hex, print '0x...'.\n"
        "Provide your response in this format:\n"
        "THOUGHT: <your reasoning>\n"
        "```python\n<your code>\n```"
    )

    for attempt in range(3):
        response = env.small(python_prompt, temperature=0.0)
        
        # Extraction logic
        code = None
        if "```python" in response:
            code = response.split("```python")[1].split("```")[0].strip()
        elif "```" in response:
            code = response.split("```")[1].split("```")[0].strip()
            
        if code:
            # Clean up common issues like markdown or extra text in code block
            lines = code.splitlines()
            cleaned_lines = []
            for line in lines:
                if line.strip().startswith("#") or not line.strip():
                    cleaned_lines.append(line)
                else:
                    cleaned_lines.append(line)
            code = "\n".join(cleaned_lines)

            try:
                result = env.python(code)
                if result["stderr"] == "":
                    stdout = result["stdout"].strip()
                    if stdout:
                        # Success!
                        return stdout
                else:
                    # Update prompt with error for retry
                    python_prompt = (
                        "The previous Python code failed.\n"
                        "Error: " + result["stderr"] + "\n"
                        "Task: " + task + "\n"
                        "Please fix the code and provide the corrected version in a ```python block."
                    )
            except Exception as e:
                python_prompt = f"Python execution error: {str(e)}. Task: {task}. Fix the code."
        else:
            # If no code block found, move to Stage 2
            break

    # Stage 2: Direct Answer (for tasks where code is overkill or fails)
    # We use a more descriptive prompt to guide the small model.
    direct_prompt = (
        "Task: " + task + "\n\n"
        "Provide the final answer clearly. "
        "If it is a single word, provide only that word. "
        "If it is a number, provide only the number. "
        "If it is a list, provide it in the requested format."
    )
    
    direct_response = env.small(direct_prompt, temperature=0.0)
    
    # Stage 3: Final Polish (Format Correction)
    # If the small model gave a sentence instead of a value, we try to extract it.
    # This is a "last ditch" attempt to clean the output.
    if len(direct_response.split()) > 10: # It's likely a sentence
        cleanup_prompt = (
            "The user wants only the final answer for the following task. "
            "Extract only the core answer from the text below. "
            "Do not include any conversational filler.\n\n"
            "Task: " + task + "\n"
            "Response: " + direct_response + "\n\n"
            "Final Answer:"
        )
        direct_response = env.small(cleanup_prompt, temperature=0.0)

    return direct_response.strip()

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI engineer. You are improving an autonomous agent.\n"
        "The agent uses a small model to solve tasks by either writing Python code or answering directly.\n\n"
        "CURRENT SCORE: " + str(report["score"]) + "\n"
        "FAILURES:\n" + cases + "\n\n"
        "ANALYSIS OF FAILURES:\n"
        "1. Mathematical errors: The small model's code might be wrong or it might not be using code for math.\n"
        "2. Formatting errors: The answer was correct but in the wrong format (e.g., list vs string, hex vs decimal).\n"
        "3. Logic/Reasoning: The small model failed to grasp the logic of the question.\n"
        "4. Extraction: The code extraction logic might be too brittle.\n\n"
        "INSTRUCTIONS:\n"
        "Rewrite the 'solve' function to be more robust. "
        "Consider: \n"
        "- Improving the Python code generation prompt (Chain of Thought).\n"
        "- Improving the fallback mechanism when code fails.\n"
        "- Adding a 'formatting' step to ensure the output matches the expected style.\n"
        "- Using the small model more effectively for reasoning before coding.\n\n"
        "The full environment documentation is below:\n" + env.doc + "\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "Return the full improved code in a single ```python block."
    )
    
    # Use the big model to generate the improvement
    return extract(env.big(prompt))
