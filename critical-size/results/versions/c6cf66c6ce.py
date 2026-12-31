
"""Version 2. Robust code-generation with iterative debugging and multi-strategy fallback."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    import re
    # Look for ```python ... ``` or ``` ... ```
    pattern = r"```(?:python)?\s*(.*?)\s*```"
    matches = re.findall(pattern, reply, re.DOTALL)
    if not matches:
        # Fallback to manual split if regex fails
        parts = reply.split("```")[1:]
        if not parts: return reply
        matches = [p.split("```")[0].strip() for p in parts]
    
    for b in matches:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b: return b
        except:
            continue
    return matches[0] if matches else reply

def solve(task, env):
    """
    Answer one task using a multi-step strategy:
    1. Attempt to write and run a Python script (best for math/logic).
    2. If that fails, attempt a 'Chain of Thought' reasoning via small model.
    3. If that fails, try a direct answer.
    """
    
    # Strategy 1: Python Scripting (The "Programmer" approach)
    # We ask the model to write a script that handles the specific task.
    # We include a template to ensure it prints exactly what is needed.
    
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print the final answer to stdout and nothing else. "
        "For math, use high precision. For logic/counting, write the full simulation or calculation. "
        "If the answer is a string, print it exactly. "
        "Use only the standard library."
    )
    
    # We allow up to 3 attempts to fix the code if it fails.
    code_attempts = 3
    last_error = ""
    current_prompt = code_prompt
    
    for i in range(code_attempts):
        code_reply = env.small(current_prompt, temperature=0.0)
        code = extract(code_reply)
        
        # Basic cleanup if extract didn't catch everything
        if "def solve" in code and "def improve" in code:
            # If the model returned the whole file, we need just the code block
            # This is a heuristic for when extract() gets the whole file
            import sys
            import io
            # This is a bit hacky, but we'll try to isolate the logic
            # Instead, we'll rely on the fact that the model should only return the code block.
            pass

        result = env.python(code)
        if result["stderr"] == "":
            ans = result["stdout"].strip()
            if ans:
                return ans
        else:
            last_error = result["stderr"]
            current_prompt = (
                f"The previous Python code failed with error: {last_error}\n"
                f"Original Task: {task}\n"
                "Please fix the code and provide only the corrected Python script."
            )

    # Strategy 2: Chain of Thought (The "Thinker" approach)
    # If Python fails, the task might be linguistic or require reasoning 
    # that is hard to script in one go.
    
    cot_prompt = (
        f"Task: {task}\n\n"
        "Think step by step to solve this. "
        "After your reasoning, provide the final answer on a new line starting with 'ANSWER: '."
    )
    
    cot_reply = env.small(cot_prompt, temperature=0.0)
    if "ANSWER:" in cot_reply:
        return cot_reply.split("ANSWER:")[-1].strip()

    # Strategy 3: Direct Fallback
    # Final attempt: just ask for the answer.
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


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
        + "\n\nImprove the solve() function. Current issues observed:\n"
        "- It failed on simple counting/math (likely bad code generation).\n"
        "- It failed on linguistic/logic tasks (likely bad parsing or direct response).\n"
        "- It failed on formatting (e.g., hex vs decimal, or string exactness).\n\n"
        "Make the code-generation loop more robust (retry with error messages) and ensure the fallback "
        "mechanisms (Chain of Thought) are distinct and useful. Ensure extract() is robust."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
