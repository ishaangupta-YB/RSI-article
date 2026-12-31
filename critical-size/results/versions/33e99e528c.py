"""Version 3. Improved solve() with multi-step reasoning, robust parsing, and improved fallback logic."""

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
    Improved solve strategy:
    1. Thought-Chain + Python: Use the small model to reason step-by-step 
       and then write code to verify the math/logic.
    2. Robust Output Extraction: Use regex-like cleaning to find the answer 
       within the code's stdout.
    3. Multi-stage Retry: If code fails, try a 'fix' prompt.
    4. Direct Fallback: If code is impossible, ask for a direct answer.
    """

    def clean_output(text):
        """Remove common conversational filler from the model's output."""
        text = text.strip()
        # Remove common prefixes
        prefixes = ["The answer is ", "Result: ", "Answer: ", "The result is ", "Final answer: "]
        for p in prefixes:
            if text.lower().startswith(p.lower()):
                text = text[len(p):].strip()
        return text

    def run_code(code_str):
        # Robustly extract code block from potential markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove any leading/trailing non-code text that might have slipped in
        lines = code_str.splitlines()
        code_lines = []
        started = False
        for line in lines:
            if "def " in line or "import " in line or line.strip() and not started:
                if "import" in line or "def" in line or line.strip() == "" or line.startswith("#"):
                    started = True
                else:
                    continue
            if started:
                code_lines.append(line)
        
        final_code = "\n".join(code_lines)
        
        try:
            res = env.python(final_code)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Reasoning + Code
    # We ask the model to perform "Chain of Thought" inside the code or before it.
    # Since we only have 3 calls, we'll ask for a script that includes comments for reasoning.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. \n"
        "1. Use comments to perform step-by-step reasoning (Chain of Thought).\n"
        "2. Perform all calculations in the code to ensure accuracy.\n"
        "3. For probability, use the 'fractions' module for exact results.\n"
        "4. For base conversions, use int(x, base) and format/bin/hex.\n"
        "5. The script MUST print ONLY the final answer as its last line of output.\n"
        "6. If the answer is a word or string, print it exactly.\n"
        "Provide the code block."
    )
    
    code_resp = env.small(prompt, temperature=0.0)
    output, error = run_code(code_resp)
    
    if output:
        # Basic cleaning: if the model printed "The answer is 372", we want "372"
        return clean_output(output)

    # Stage 2: Debugging
    if error:
        prompt_retry = (
            f"Task: {task}\n"
            f"The previous Python code failed.\n"
            f"Code:\n{code_resp}\n"
            f"Error: {error}\n\n"
            "Fix the code. Ensure it handles the logic correctly and prints only the final answer."
        )
        code_resp = env.small(prompt_retry, temperature=0.0)
        output, error = run_code(code_resp)
        if output:
            return clean_output(output)

    # Stage 3: Direct Answer (Last Resort)
    # If code-based approach fails, the task might be a linguistic or simple logic one.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. No explanation, no preamble, no extra text. "
        "If the answer is a number, just the number. If it's a string, just the string."
    )
    ans = env.small(fallback_prompt, temperature=0.0).strip()
    return clean_output(ans)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI developer. Improve the 'solve' function to handle more diverse tasks.\n"
        "Current score: " + str(report["score"]) + "\n\n"
        "Failures Analysis:\n" + cases + "\n\n"
        "Key improvement areas:\n"
        "- Parsing: The model often includes 'The answer is...' in its stdout. Improve cleaning.\n"
        "- Math/Logic: Ensure the prompt encourages using 'fractions' for probability and 'math' for precision.\n"
        "- Base Conversion: Explicitly mention handling base conversions in the prompt.\n"
        "- Format: The user wants exact matches. If the expected is '372' and we got 'The answer is 372', we fail.\n"
        "- Logic: Some tasks (like the 'Charles' friend task) require deep logical reasoning before coding.\n\n"
        "Rewrite the entire file. Keep 'extract', 'solve', and 'improve' signatures.\n"
        "Use the following doc as a guide:\n" + env.doc
    )
    return extract(env.big(prompt))