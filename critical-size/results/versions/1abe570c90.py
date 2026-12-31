"""Version 3. Improved solve() with Chain-of-Thought, scratchpad, and robust Python verification."""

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
    1. Use a 'Scratchpad' approach: Ask the small model to reason step-by-step 
       and then write code.
    2. Code-First: Attempt to solve via Python, but prompt for logic-heavy code.
    3. Verification: If code output doesn't match expectations, use the error to fix.
    4. Final fallback: Direct answer with strict formatting instructions.
    """

    def run_python(code_str):
        # Clean markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove any leading/trailing text that isn't part of the code
        # We look for the first line that looks like code or a def
        lines = code_str.splitlines()
        code_lines = []
        found_code = False
        for line in lines:
            if any(kw in line for kw in ["import ", "def ", "print(", "x =", "y =", "return ", "from "]) or not found_code:
                if line.strip().startswith("#") and not found_code:
                    continue
                found_code = True
                code_lines.append(line)
        
        final_code = "\n".join(code_lines)
        
        try:
            res = env.python(final_code)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # --- Step 1: Reasoning + Code Generation ---
    # We ask for a thought process (scratchpad) then the code.
    # This helps the small model avoid mental math errors.
    prompt_v1 = (
        f"Task: {task}\n\n"
        "Step 1: Think step-by-step about the problem. Write your reasoning in a <thought> block.\n"
        "Step 2: Write a Python script to calculate the exact answer. "
        "The script MUST print the final answer as its ONLY output. "
        "Use the 'fractions' module for probability and 'math' for calculations. "
        "If the answer is a string, print the string exactly.\n"
        "Wrap your code in a ```python block."
    )
    
    resp = env.small(prompt_v1, temperature=0.0)
    
    # Extract code from the response
    import re
    code_match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
    if not code_match:
        # Try fallback if no block found
        code_str = resp
    else:
        code_str = code_match.group(1)

    output, error = run_python(code_str)
    
    if output:
        # Basic heuristic: if the code output is a single line/number, it's likely the answer.
        # We strip potential extra whitespace/newlines.
        return output.split('\n')[0].strip()

    # --- Step 2: Self-Correction ---
    if error:
        prompt_v2 = (
            f"Task: {task}\n"
            f"The previous Python code failed.\n"
            f"Error: {error}\n"
            f"Code attempted:\n{code_str}\n\n"
            "Please fix the code and provide the corrected version in a ```python block. "
            "Ensure the final answer is printed alone."
        )
        resp = env.small(prompt_v2, temperature=0.0)
        code_match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
        code_str = code_match.group(1) if code_match else resp
        output, error = run_python(code_str)
        if output:
            return output.split('\n')[0].strip()

    # --- Step 3: Final Fallback (Direct Answer) ---
    # If code fails, we try a very strict direct prompt.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. No explanation. No extra text. "
        "If it's a fraction, use 'a/b' format. If it's a hex number, use '0x...' format."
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
        "- Small model failed to write correct code for math/logic.\n"
        "- Small model's output format was wrong (extra text).\n"
        "- Small model couldn't handle complex logic like probability or base conversion.\n"
        "- Code execution returned errors.\n\n"
        "Improve the prompting, the error handling, or the strategy (e.g., adding more reasoning steps or better code cleaning). "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))