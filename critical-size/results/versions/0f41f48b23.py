
"""Version 2. Improved solve() with robust code extraction, multi-step reasoning, and specific formatting handling."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback: if no python block, check if the whole reply is code
        try:
            compile(reply.strip(), "agent.py", "exec")
            return reply.strip()
        except:
            raise ValueError("no file in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            return b.strip()
        except (SyntaxError, ValueError):
            continue
    return blocks[0].strip()

def solve(task, env):
    """
    Answer one task using a robust Python-centric approach.
    """
    
    def run_code(code):
        """Helper to run code and return stdout/stderr."""
        try:
            # Clean code from common LLM artifacts
            code = code.strip()
            if "```" in code:
                code = code.split("```")[1]
                if code.startswith("python"):
                    code = code[6:]
                code = code.split("```")[0].strip()
            
            result = env.python(code)
            return result["stdout"].strip(), result["stderr"].strip()
        except Exception as e:
            return "", str(e)

    # Step 1: Generate a Python script. 
    # We explicitly tell the model to handle edge cases, formatting, and use print().
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script MUST print the final answer as the ONLY output. "
        "If the task asks for a specific format (like a fraction '1/60', a hex value '0x1', "
        "a list 'a, b, c', or a specific word), ensure the print statement matches that format exactly.\n"
        "Use the standard library only. For math problems, use precise calculations (e.g., fractions module if needed)."
    )
    
    response = env.small(prompt, temperature=0.0)
    code = response

    # Step 2: Execute and Refine loop
    for attempt in range(3):
        stdout, stderr = run_code(code)
        
        if not stderr:
            if stdout:
                # Check if the output is empty but the code ran (might be a logic error)
                # If stdout is empty, we might need to try a different prompt.
                return stdout
            else:
                # If stdout is empty, the model forgot to print.
                code = env.small(f"The code ran but produced no output. Ensure you use print() to output the result. Code:\n{code}", temperature=0.0)
                continue

        # If there was an error, try to fix it
        fix_prompt = (
            f"The following Python code failed with error:\n{stderr}\n"
            f"Code:\n{code}\n\n"
            "Fix the code so it runs correctly and prints the final answer as the ONLY output. "
            "Provide only the corrected Python code."
        )
        code = env.small(fix_prompt, temperature=0.0)

    # Step 3: Final Fallback - Direct Small Model call
    # If code fails, we ask the model to think step-by-step and then provide the answer.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Solve this task carefully. Think step by step. "
        "Finally, provide the answer alone on the last line."
    )
    fallback_response = env.small(fallback_prompt, temperature=0.0)
    
    # Try to extract the last line as the answer
    lines = [line.strip() for line in fallback_response.strip().split('\n') if line.strip()]
    return lines[-1] if lines else fallback_response.strip()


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
        + "\n\nSTRATEGY TIPS:\n"
        "- Many tasks require specific output formats (fractions, hex, comma-separated lists).\n"
        "- The small model often fails at arithmetic but is okay at writing Python. Use the 'fractions' or 'decimal' modules in the generated code for precision.\n"
        "- If the code produces no stdout, the model likely forgot to 'print()'.\n"
        "- For logic/relationship tasks, the small model might need more 'Chain of Thought' prompting if Python isn't viable.\n"
        "- Ensure the code extraction logic is very robust to various markdown styles.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
