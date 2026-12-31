
"""Version 2. Enhanced solve() with robust extraction, multi-stage reasoning, and verification."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback: try to find any code block
        import re
        code_blocks = re.findall(r"```(?:python)?\n(.*?)\n```", reply, re.DOTALL)
        if code_blocks:
            for block in code_blocks:
                if "def solve" in block and "def improve" in block:
                    return block
            return code_blocks[0]
        raise ValueError("no file in the reply")
    
    # Try to find the block containing both functions
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]

def solve(task, env):
    """
    Answer one task using a multi-step approach:
    1. Attempt to solve via a Python script (best for math/logic).
    2. If that fails, use a 'Chain of Thought' approach with the small model.
    3. Use the small model to verify or refine the answer.
    """

    def run_python_attempt(prompt_text):
        response = env.small(prompt_text, temperature=0.0)
        code = response
        if "```python" in response:
            code = response.split("```python")[1].split("```")[0].strip()
        elif "```" in response:
            code = response.split("```")[1].split("```")[0].strip()
        
        # Remove any leading/trailing non-code text if it didn't use fences correctly
        # This is a naive cleanup; the prompt tries to prevent this.
        lines = code.splitlines()
        clean_lines = []
        found_start = False
        for line in lines:
            if "import" in line or "def " in line or "print(" in line or "x =" in line:
                found_start = True
            if found_start:
                clean_lines.append(line)
        
        if not clean_lines:
            code = response.strip()
        else:
            code = "\n".join(clean_lines)

        try:
            res = env.python(code)
            if res["stderr"] == "":
                return res["stdout"].strip()
        except Exception:
            pass
        return None

    # --- Strategy 1: Pure Python (for math, logic, coding) ---
    python_prompt = (
        "Write a Python script to solve this task. "
        "The script must calculate the answer and print ONLY the final answer to stdout. "
        "Do not print explanations. Use standard library only.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON SCRIPT:"
    )
    ans = run_python_attempt(python_prompt)
    if ans:
        return ans

    # --- Strategy 2: Chain of Thought + Python (for complex reasoning) ---
    # We ask the model to think, then write code, then we extract the code.
    cot_prompt = (
        "Solve this task step by step. First, reason about the logic. "
        "Second, write a Python script that implements this logic and prints the result. "
        "The script should print ONLY the final answer.\n\n"
        "TASK: " + task + "\n\n"
        "REASONING AND PYTHON CODE:"
    )
    ans = run_python_attempt(cot_prompt)
    if ans:
        return ans

    # --- Strategy 3: Direct Answer with Verification (for text/cipher/simple tasks) ---
    # If Python is overkill or fails, ask for the answer directly.
    direct_prompt = (
        "Solve the following task. Provide only the final answer, nothing else.\n\n"
        "TASK: " + task + "\n\n"
        "FINAL ANSWER:"
    )
    ans = env.small(direct_prompt, temperature=0.0).strip()
    
    # Simple cleanup for common model artifacts
    for filler in ["Answer: ", "The answer is ", "Result: "]:
        if ans.startswith(filler):
            ans = ans[len(filler):].strip()
    
    # If the answer looks like it contains a lot of text, try to extract the core
    if len(ans.split()) > 15:
        # Maybe it's a cipher or a list? Try asking for just the answer again.
        ans = env.small("Provide only the final answer for: " + task, temperature=0.0).strip()

    return ans

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI programmer improving a self-improving agent. "
        "The agent's `solve()` function uses a small, weak LLM to solve tasks via Python or direct answers. "
        "The current version has a low score. You must improve the robustness and success rate of `solve()`.\n\n"
        "CRITICAL IMPROVEMENT AREAS:\n"
        "1. Code Extraction: The current extraction is fragile. Use regex or more robust logic to find Python code.\n"
        "2. Task Versatility: Some tasks are math (Python is good), some are text/ciphers (Python is hard), "
        "some are logic/relation (Python is good). Ensure the agent tries the right tool.\n"
        "3. Verification: If a Python script returns '0.0' or an error, try a different approach.\n"
        "4. Prompt Engineering: Improve the prompts sent to `env.small` to get cleaner, more accurate results.\n"
        "5. Handling Edge Cases: Handle cases where the model provides conversational text instead of just the answer.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReturn the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improvement
    return extract(env.big(prompt))
