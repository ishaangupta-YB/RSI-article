"""Version 3. Improved solve() with Chain-of-Thought, advanced code extraction, and multi-attempt logic."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        if "```" in reply:
            parts = [reply.split("```")[1].split("```")[0]]
        else:
            return reply # Fallback to raw text if no fence found
            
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
    Enhanced solve() strategy:
    1. Use Chain-of-Thought to reason before generating code.
    2. Attempt to solve via Python (the most reliable method for math/logic).
    3. If Python fails, attempt a direct answer with reasoning.
    4. If direct answer fails, try a final 'correction' prompt.
    """

    def run_python(code_str):
        # Robust cleaning of the code string
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove any leading/trailing non-code text that might be in the block
        lines = code_str.splitlines()
        cleaned_lines = []
        found_def = False
        for line in lines:
            if "def solve" in line or "import" in line or line.strip():
                cleaned_lines.append(line)
                if "def solve" in line: found_def = True
            elif found_def:
                cleaned_lines.append(line)
        
        final_code = "\n".join(cleaned_lines)
        
        try:
            res = env.python(final_code)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # --- PHASE 1: Reasoning + Code ---
    # We ask the model to think first. This improves the quality of the generated code.
    prompt_code = (
        f"Task: {task}\n\n"
        "Step 1: Think step-by-step about the logic, math, or transformations needed.\n"
        "Step 2: Write a Python script to solve this. The script MUST include a 'def solve(task, env):' "
        "function (though you can just write a script that prints the answer) and print the "
        "EXACT final answer as the only output. Use high precision for math (e.g., Decimal or Fraction).\n"
        "Provide your response in this format:\n"
        "THOUGHT:\n<your reasoning>\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    resp = env.small(prompt_code, temperature=0.0)
    
    # Try to extract code from the CoT response
    code_part = ""
    if "```python" in resp:
        code_part = resp.split("```python")[1].split("```")[0].strip()
    elif "CODE:" in resp:
        code_part = resp.split("CODE:")[1].strip()
    else:
        code_part = resp

    output, error = run_python(code_part)
    if output:
        return output

    # --- PHASE 2: Self-Correction (Code focus) ---
    if error or not output:
        prompt_fix = (
            f"Task: {task}\n"
            f"The previous code failed.\n"
            f"Error: {error}\n"
            f"Code attempted:\n{code_part}\n\n"
            "Please provide a corrected Python script. Ensure it handles edge cases and prints "
            "only the final answer. Format: CODE:\n```python\n<code here>\n```"
        )
        resp_fix = env.small(prompt_fix, temperature=0.0)
        if "```python" in resp_fix:
            code_part = resp_fix.split("```python")[1].split("```")[0].strip()
        else:
            code_part = resp_fix
        output, error = run_python(code_part)
        if output:
            return output

    # --- PHASE 3: Direct Answer (No code) ---
    # If code is too hard, try to get the model to just reason and answer.
    prompt_direct = (
        f"Task: {task}\n\n"
        "Solve this task. Think carefully. Provide the final answer and nothing else. "
        "If it's a math problem, provide the exact number or reduced fraction. "
        "If it's a word problem, provide the exact word/phrase."
    )
    direct_resp = env.small(prompt_direct, temperature=0.0).strip()
    
    # Final attempt: If the direct response is too long or contains "The answer is...", 
    # we try one last time to extract just the core answer.
    if len(direct_resp) > 100 or "is" in direct_resp.lower():
        prompt_clean = (
            f"The user wants only the final answer. "
            f"From this response: '{direct_resp}', extract only the final answer/value."
        )
        direct_resp = env.small(prompt_clean, temperature=0.0).strip()

    return direct_resp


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
        + "\n\nAnalyze the failures. Note: \n"
        "- Some math errors (probability, base conversion) suggest the code was imprecise.\n"
        "- Some logic errors (family relations, counting) suggest the code or reasoning was flawed.\n"
        "- Some formatting errors suggest the output included extra text.\n"
        "Improve the 'solve' function's robustness, the reasoning (CoT) process, and the way it extracts/cleans answers."
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))