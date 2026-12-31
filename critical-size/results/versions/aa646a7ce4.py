
"""Version 2. Improved solve() with a more robust execution loop, better code extraction, and a multi-attempt strategy including direct reasoning and code verification."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    import re
    # Look for ```python ... ``` blocks
    pattern = r"```python\s*(.*?)\s*```"
    matches = re.findall(pattern, reply, re.DOTALL)
    if matches:
        # If multiple blocks, we look for the one containing both solve and improve
        for m in matches:
            if "def solve" in m and "def improve" in m:
                return m
        return matches[-1] # Return the last one as a heuristic
    
    # Fallback to the original logic if regex fails
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Try a very loose extraction if no python fence is found
        if "def solve" in reply:
            start = reply.find("def solve")
            end = reply.rfind(FENCE)
            if end > start:
                return reply[start:end]
        raise ValueError("no file in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
        except: continue
    return blocks[0]

def solve(task, env):
    """Answer one task using a multi-stage approach: Code execution, then direct reasoning."""
    
    def clean_output(text):
        """Strip common junk from model outputs."""
        import re
        text = text.strip()
        # Remove markdown code blocks if they were returned as text
        text = re.sub(r'^```(?:python)?\n?', '', text)
        text = re.sub(r'\n```$', '', text)
        # Remove leading/trailing quotes
        text = text.strip('"\'')
        return text.strip()

    def try_python(prompt_suffix):
        """Attempts to solve via Python code."""
        prompt = (
            f"Task: {task}\n\n"
            f"{prompt_suffix}\n\n"
            "Write a Python script to solve this. The script must print ONLY the final answer. "
            "Do not include any other text or explanations. "
            "Use only the standard library."
        )
        
        # 1. Generate code
        resp = env.small(prompt, temperature=0.0)
        import re
        code_match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
        code = code_match.group(1) if code_match else resp.strip()
        
        # Cleanup code: remove prose before/after the code block if the small model failed regex
        if "import " not in code and "print(" not in code and "def " not in code:
            # Try to find a line that looks like code
            lines = code.split('\n')
            code_lines = [l for l in lines if any(x in l for x in ['print', 'import', '=', '+', '-', '*', '/'])]
            if code_lines:
                code = "\n".join(code_lines)
            else:
                return None

        # 2. Execute code
        for attempt in range(3): # Up to 3 attempts to run/fix
            try:
                res = env.python(code)
                if res["stderr"]:
                    # Attempt to fix
                    fix_prompt = f"The following Python code failed:\n{code}\nError: {res['stderr']}\nFix the code and provide ONLY the corrected code block."
                    fix_resp = env.small(fix_prompt, temperature=0.0)
                    fix_match = re.search(r"```python\s*(.*?)\s*```", fix_resp, re.DOTALL)
                    code = fix_match.group(1) if fix_match else fix_resp.strip()
                    continue
                
                if res["stdout"].strip():
                    return clean_output(res["stdout"])
                else:
                    return None
            except:
                return None
        return None

    # Strategy 1: Python execution (Best for math, logic, and transformations)
    # We try two different prompts to increase variety in code generation
    code_result = try_python("Provide a Python script to compute the answer.")
    if code_result:
        return code_result

    # Strategy 2: Direct reasoning (Best for wordplay, relationships, and simple questions)
    # If code fails, the task might be linguistic.
    direct_prompt = (
        f"Task: {task}\n\n"
        "Provide the answer directly. Do not provide any explanation, just the answer."
    )
    direct_resp = env.small(direct_prompt, temperature=0.0)
    if direct_resp.strip():
        return clean_output(direct_resp)

    # Strategy 3: Final fallback - Very strict "answer only"
    return env.small(f"Question: {task}\nAnswer (one word or number only):", temperature=0.0).strip()

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The goal is to maximize the score in the 'solve' function.\n\n"
        "Current Score: " + str(report["score"]) + "\n"
        "Failed Tasks:\n" + cases + "\n\n"
        "Analysis of failures:\n"
        "- Some tasks are math/logic: Python code is good, but the code must be robust.\n"
        "- Some tasks are linguistic/reasoning: Python code might fail or the small model might output junk.\n"
        "- Some tasks are formatting-sensitive: The output must match the expected exactly.\n\n"
        "Improvement ideas:\n"
        "1. Improve code extraction (regex and cleaning).\n"
        "2. Improve the 'solve' logic: If code fails, try a different way to prompt the small model.\n"
        "3. Add a 'cleaning' step for the final answer to remove common small-model artifacts (like 'The answer is...').\n"
        "4. Use more robust error handling when running env.python.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use big model to generate the improvement
    improved_code = env.big(prompt)
    return extract(improved_code)
