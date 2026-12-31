"""Version 3. Improved solve() with internal reasoning, robust extraction, and multi-stage verification."""

FENCE = "`" * 3

def extract_code(text):
    """Extracts the first valid Python code block from the text."""
    if "```python" in text:
        parts = text.split("```python")
        for part in parts[1:]:
            code = part.split("```")[0].strip()
            try:
                compile(code, "<string>", "exec")
                return code
            except:
                continue
    elif "```" in text:
        parts = text.split("```")
        for part in parts[1::2]: # Check blocks
            code = part.strip()
            try:
                compile(code, "<string>", "exec")
                return code
            except:
                continue
    return None

def solve(task, env):
    """
    Improved solve() strategy:
    1. Thought Stage: Use small model to brainstorm logic/steps (internal monologue).
    2. Code Stage: Write a Python script based on the thought process.
    3. Verification: Run code, capture output, and if it fails or looks wrong, retry with error feedback.
    4. Final Fallback: Direct answer if code fails.
    """

    def run_python(code):
        # Ensure code is clean for execution
        try:
            res = env.python(code)
            if res["stderr"] and not res["stdout"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # --- STAGE 1: REASONING & CODE GENERATION ---
    # We ask for a 'Chain of Thought' followed by code to increase accuracy.
    # We instruct the model to print ONLY the final answer.
    
    prompt = (
        f"Task: {task}\n\n"
        "Step 1: Think step-by-step about the logic, math, or transformations required.\n"
        "Step 2: Write a Python script to compute the answer. "
        "The script MUST print the final answer as its ONLY output. "
        "Do not print 'The answer is:', just the value.\n"
        "Format your response as:\n"
        "THOUGHT:\n<your reasoning>\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    resp = env.small(prompt, temperature=0.0)
    
    # Extract code from the response
    code = extract_code(resp)
    
    if code:
        output, error = run_python(code)
        if output:
            # Success!
            return output
        else:
            # --- STAGE 2: SELF-CORRECTION ---
            # The code failed. Provide the error and the original task.
            retry_prompt = (
                f"Task: {task}\n"
                f"My previous code failed with error: {error}\n"
                f"Previous code:\n{code}\n\n"
                "Please fix the code. Ensure it handles all edge cases and prints ONLY the result."
            )
            resp_retry = env.small(retry_prompt, temperature=0.0)
            code_retry = extract_code(resp_retry)
            if code_retry:
                output_retry, error_retry = run_python(code_retry)
                if output_retry:
                    return output_retry

    # --- STAGE 3: DIRECT ANSWER (FALLBACK) ---
    # If code generation is too hard, ask for a direct answer.
    # We use a very strict prompt to avoid "All test cases passed!" or conversational filler.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No explanation, no preamble, no 'The answer is'. "
        "Just the value/string/number."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Analyze failures and improve the agent's logic/prompting."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an AI agent improving your own code. Your goal is to increase the score of 'solve()'.\n"
        "The current version failed on several tasks. Analyze the patterns.\n\n"
        "Common failures observed:\n"
        "1. Logic errors (e.g., counting legs, probability, sequence logic).\n"
        "2. Formatting errors (e.g., extra text like 'All test cases passed!' or 'The answer is...').\n"
        "3. Extraction errors (e.g., failing to find the code in the model's response).\n"
        "4. Math errors (e.g., incorrect calculations in the small model's head).\n\n"
        "Improvement ideas:\n"
        "- Improve the 'extract_code' function to be more robust.\n"
        "- Improve the 'solve' prompt to enforce a 'Thought/Code' structure.\n"
        "- Ensure the Python script is designed to be extremely precise (use decimal or fractions).\n"
        "- Add a final verification step where the code checks its own result if possible.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n\n"
        "Return the improved source code inside a single " + FENCE + "python block."
    )
    
    # Use the big model to generate the improvement
    new_source = env.big(prompt)
    # Use the extract function to ensure we only return the code block
    return extract_code(new_source)