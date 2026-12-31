"""Version 3. Improved solve() with multi-stage reasoning, code-first strategy, and robust output parsing."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        if "```" in reply:
            parts = [reply.split("```")[1].split("```")[0]]
        else:
            raise ValueError("no file in the reply")
            
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        b = b.strip()
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b: return b
        except (SyntaxError, ValueError): 
            continue
    return blocks[0]

def solve(task, env):
    """
    Improved solve() strategy:
    1. Attempt to solve using a Python script (the most reliable method for math/logic).
    2. If code fails, attempt a 'Chain of Thought' reasoning approach via small model.
    3. If code succeeds, clean the output rigorously.
    4. Fallback to direct answer.
    """

    def clean_output(text):
        """Remove common conversational filler and extract the core answer."""
        text = text.strip()
        # Remove common prefixes/suffixes
        prefixes = ["Answer: ", "The answer is ", "Result: ", "Final answer: "]
        for p in prefixes:
            if text.lower().startswith(p.lower()):
                text = text[len(p):].strip()
        
        # If the model included "All test cases passed!" or similar, we need to handle it
        if "All test cases passed!" in text:
            return "" # Trigger failure
            
        return text

    def run_code(code_str):
        # Clean markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        try:
            res = env.python(code_str)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # --- STRATEGY 1: Python Scripting (Primary) ---
    # We prompt for a script that does the heavy lifting.
    # We instruct it to be extremely careful with types (float vs int vs fraction).
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "Requirements:\n"
        "1. Use the 'math' and 'fractions' modules if needed for precision.\n"
        "2. Print ONLY the final answer as the result of the script.\n"
        "3. If the answer is a probability, check if the task asks for a decimal or a fraction.\n"
        "4. If the answer is a hex value, ensure it is formatted correctly.\n"
        "5. For string tasks, perform the exact transformation required.\n"
        "Provide ONLY the Python code block."
    )
    
    code_resp = env.small(code_prompt, temperature=0.0)
    output, error = run_code(code_resp)
    
    if output and "All test cases passed!" not in output:
        # Attempt to verify if the output is just a single word/number/fraction
        return clean_output(output)

    # --- STRATEGY 2: Self-Correction (Code) ---
    if error:
        retry_prompt = (
            f"The Python code failed. Task: {task}\n"
            f"Code:\n{code_resp}\n"
            f"Error: {error}\n\n"
            "Fix the code. Ensure it handles all edge cases and prints only the answer."
        )
        code_resp = env.small(retry_prompt, temperature=0.0)
        output, error = run_code(code_resp)
        if output and "All test cases passed!" not in output:
            return clean_output(output)

    # --- STRATEGY 3: Chain of Thought (Reasoning) ---
    # If code fails, the task might be a linguistic/logic puzzle better suited for reasoning.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step. "
        "After your reasoning, provide the final answer on a new line starting with 'FINAL_ANSWER: '."
    )
    cot_resp = env.small(cot_prompt, temperature=0.0)
    if "FINAL_ANSWER:" in cot_resp:
        final_part = cot_resp.split("FINAL_ANSWER:")[-1].strip()
        return clean_output(final_part)

    # --- STRATEGY 4: Direct Fallback ---
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. No explanation."
    )
    return clean_output(env.small(fallback_prompt, temperature=0.0))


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
        + "\n\nAnalyze why the previous version failed. \n"
        "Common issues observed in previous runs:\n"
        "- Small model outputting 'All test cases passed!' instead of the answer.\n"
        "- Small model failing to format math (e.g., decimal vs fraction).\n"
        "- Small model failing at logic/relationship tasks (e.g., 'What is Emily to William?').\n"
        "- Small model failing at Caesar ciphers or string reversals.\n"
        "- Small model failing at complex counting (e.g., animal legs).\n"
        "\nImprove the code to: \n"
        "1. Better clean the output of the code and the model.\n"
        "2. Use a 'Chain of Thought' reasoning step if code fails.\n"
        "3. Be more robust in how it extracts the final answer from the model's text."
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))