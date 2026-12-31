
"""Version 2. Improved solve() with a multi-stage reasoning loop: Code generation, Execution, and Self-Correction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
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
    Answer one task using a loop of:
    1. Attempting to write and run a Python script.
    2. If it fails or gives wrong-looking results, use the error/output to fix the code.
    3. If code fails entirely, fallback to a direct small model query.
    """

    def try_code(prompt_modifier, attempt_count=0):
        # We construct a prompt that forces the model to write a robust script.
        # We ask it to include the logic and print ONLY the final answer.
        prompt = (
            f"Task: {task}\n\n"
            f"Instruction: {prompt_modifier}\n"
            "Write a Python script to solve this. The script must print ONLY the final answer to stdout. "
            "Do not print explanations, headers, or extra text. "
            "Use the standard library only."
        )

        code_reply = env.small(prompt, temperature=0.0)
        
        # Extract code
        code = ""
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in code_reply:
            code = code_reply.split("```")[1].split("```")[0].strip()
        else:
            code = code_reply.strip()
        
        # Basic cleanup of common LLM mistakes in code blocks
        if code.startswith("python"):
            code = code[6:].strip()

        if not code:
            return None, None

        # Run the code
        result = env.python(code)
        return result, code

    # Stage 1: Initial attempt
    result, code = try_code("Solve the task by writing a Python script.")
    
    # Stage 2: Iterative refinement (up to 3 attempts total)
    for i in range(2):
        if result and result["stderr"] == "" and result["stdout"].strip():
            # Check if the output looks like a reasonable answer (not an error message)
            ans = result["stdout"].strip()
            # If the output is suspiciously short or looks like a code error, we might retry
            if len(ans) < 1 and i < 2:
                pass 
            else:
                return ans

        # If we are here, the previous attempt failed or returned nothing.
        # We provide the error to the small model to fix the code.
        error_msg = result["stderr"] if result else "No code was generated."
        output_msg = result["stdout"] if result else "No output."
        
        new_modifier = (
            f"Your previous attempt failed.\n"
            f"Error: {error_msg}\n"
            f"Output: {output_msg}\n"
            f"Please rewrite the Python script to correctly solve the task. "
            f"Ensure it handles edge cases and prints ONLY the final answer."
        )
        result, code = try_code(new_modifier)

    # Stage 3: Final fallback - Direct question to small model
    # If code fails, we try to get the answer directly, but ask it to think.
    # Since we can't see the thinking, we ask for the answer directly.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. No explanation."
    )
    return env.small(fallback_prompt, temperature=0.0)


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
        + "\n\nImprove the solve() function. The current version uses a single-shot code generation attempt. "
        "The failed tasks show issues with: 1. Logic/Reasoning (math, counting), 2. Parsing/Formatting, 3. Complex logic (swaps, probability). "
        "Improve the loop to allow the agent to see its own errors (stderr/stdout) and retry the code generation. "
        "Ensure the code extraction is robust. If code execution fails, the agent should use the error to fix itself. "
        "Also, ensure the final answer returned is just the string requested by the task.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
