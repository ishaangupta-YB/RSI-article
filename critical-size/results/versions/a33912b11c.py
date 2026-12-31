"""Version 3. Improved solve() with a Chain-of-Thought reasoning step and robust Python execution."""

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
    Answer one task using an enhanced multi-stage approach:
    1. Thought-then-Code: Ask the small model to think step-by-step, then write code.
    2. Execution & Verification: Run code and check output.
    3. Iterative Debugging: If code fails, feed error back to the model.
    4. Direct Reasoning Fallback: If code fails, ask for a direct answer with reasoning.
    """
    
    def run_code(code_str):
        # Clean markdown and potential reasoning text
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove any leading/trailing text that isn't code
        lines = code_str.splitlines()
        cleaned_lines = []
        found_def = False
        for line in lines:
            if "def solve" in line or "import" in line or "print" in line or line.strip().startswith(" ") or line.strip() == "":
                cleaned_lines.append(line)
                if "def solve" in line: found_def = True
            elif found_def:
                cleaned_lines.append(line)
            elif line.strip():
                # If we haven't found a function yet, skip non-essential lines
                continue
        
        final_code = "\n".join(cleaned_lines)
        
        try:
            res = env.python(final_code)
            if res["stderr"]:
                return None, res["stderr"]
            # Return stripped output to handle trailing newlines/spaces
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Thought + Code Generation
    # We force the model to reason first. This helps with math and logic.
    prompt_v1 = (
        f"Task: {task}\n\n"
        "Step 1: Think step-by-step about the logic required to solve this. "
        "Step 2: Write a Python script to compute the answer. "
        "The script MUST print the final answer as its ONLY output. "
        "If the task is mathematical, use exact arithmetic (e.g., fractions or high precision). "
        "If the task is about strings or logic, implement the rules exactly. "
        "Provide your response in this format:\n"
        "THOUGHT:\n<your reasoning>\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    resp = env.small(prompt_v1, temperature=0.0)
    
    # Extract code block from the thought-based response
    code_part = resp
    if "```python" in resp:
        code_part = resp.split("```python")[1].split("```")[0]
    elif "CODE:" in resp:
        code_part = resp.split("CODE:")[1]
    
    output, error = run_code(code_part)
    
    if output:
        return output

    # Stage 2: Self-Correction
    if error:
        prompt_retry = (
            f"Task: {task}\n"
            f"The previous attempt failed.\n"
            f"Code used:\n{code_part}\n"
            f"Error: {error}\n\n"
            "Please provide a corrected Python script. "
            "Ensure the script prints ONLY the final answer. "
            "Format: CODE:\n```python\n<code here>\n```"
        )
        resp_retry = env.small(prompt_retry, temperature=0.0)
        if "```python" in resp_retry:
            code_part = resp_retry.split("```python")[1].split("```")[0]
        else:
            code_part = resp_retry
            
        output, error = run_code(code_part)
        if output:
            return output

    # Stage 3: Direct Reasoning (Final Fallback)
    # If code fails, the task might be a simple riddle or something where code is a hindrance.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. Do not include any explanation, units, or extra text. "
        "If the answer is a number, just the number. If it's a word, just the word."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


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
        + "\n\nAnalyze why the previous version failed. Common reasons: \n"
        "- The model failed to reason correctly before coding.\n"
        "- The code extraction was too brittle.\n"
        "- The model included extra text in the code or output.\n"
        "- The model failed at specific logic (e.g., base conversion, counting, or family trees).\n\n"
        "Improve the 'solve' function. Use a 'Thought-then-Code' pattern to improve reasoning. "
        "Improve code extraction logic to be more robust. Ensure the fallback is extremely clean."
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))