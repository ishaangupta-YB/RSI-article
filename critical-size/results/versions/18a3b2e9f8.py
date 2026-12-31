"""Version 3. Improved solve() using a Chain-of-Thought Python strategy and robust verification."""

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
    Improved solve() using a multi-step reasoning-to-code pipeline.
    1. Generate a 'Plan' using Chain-of-Thought.
    2. Convert Plan to a robust Python script.
    3. Execute and verify.
    4. If failure, use the small model's direct reasoning.
    """
    
    def run_code(code_str):
        # Clean markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove any leading/trailing non-code text that might have slipped in
        code_str = code_str.strip()
        
        try:
            res = env.python(code_str)
            if res["stderr"] and len(res["stderr"].strip()) > 0:
                # Check if stderr is just a warning or a real error
                if "Traceback" in res["stderr"] or "Error" in res["stderr"]:
                    return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Step 1: Ask the small model to think step-by-step and write code.
    # We explicitly ask for a "thought" block and a "code" block to improve logic.
    prompt = (
        f"Task: {task}\n\n"
        "Instructions:\n"
        "1. Analyze the task carefully. If it's math, use exact arithmetic (fractions, large integers).\n"
        "2. If it's a logic/word puzzle, think through the steps.\n"
        "3. Write a Python script to solve it. The script must print ONLY the final answer.\n"
        "4. Use the `fractions` module for probability tasks to get exact reduced fractions.\n"
        "5. For hex/binary tasks, use appropriate formatting.\n\n"
        "Format your response exactly like this:\n"
        "THOUGHT:\n<your reasoning>\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    resp = env.small(prompt, temperature=0.0)
    
    # Attempt to extract code from the structured response
    code_part = ""
    if "CODE:" in resp:
        code_part = resp.split("CODE:")[1].strip()
    elif "```python" in resp:
        code_part = resp.split("```python")[1].split("```")[0].strip()
    else:
        code_part = resp

    output, error = run_code(code_part)
    
    # If code worked, return it.
    if output:
        return output

    # Step 2: Self-Correction (Retry with error context)
    if error:
        retry_prompt = (
            f"Task: {task}\n"
            f"Previous attempt failed.\n"
            f"Code used:\n{code_part}\n"
            f"Error encountered: {error}\n\n"
            "Please provide a corrected Python script. Output only the code block."
        )
        code_resp = env.small(retry_prompt, temperature=0.0)
        output, error = run_code(code_resp)
        if output:
            return output

    # Step 3: Fallback - Direct reasoning/answer
    # If code-based approach fails, we ask for a direct answer, 
    # but we ask the model to "think" first to increase accuracy.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. Do not include any explanation or extra text."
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