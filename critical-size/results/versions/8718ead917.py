
"""Version 2. Improved solve() with iterative debugging and multi-step reasoning."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]

def solve(task, env):
    """Answer one task using an iterative code-generation and execution loop."""
    
    def try_python_approach(task_description):
        """Attempts to solve the task by generating and running Python code."""
        # We provide a template to the small model to encourage rigorous logic.
        prompt = (
            f"Task: {task_description}\n\n"
            "Write a Python script to solve this. "
            "The script must: \n"
            "1. Perform all necessary calculations or logic steps.\n"
            "2. Print ONLY the final answer as the last line of stdout.\n"
            "3. Use only the standard library.\n"
            "Do not include markdown formatting in your response, just the code."
        )
        
        for attempt in range(3):
            code_reply = env.small(prompt, temperature=0.0)
            
            # Clean code extraction
            code = code_reply.strip()
            if "```python" in code:
                code = code.split("```python")[1].split("```")[0].strip()
            elif "```" in code:
                code = code.split("```")[1].split("```")[0].strip()
            
            # If the model included text before the code, try to find the first line starting with import or a variable
            if attempt == 0 and not code.startswith(('import', 'from', 'def', 'class')):
                lines = code.split('\n')
                for i, line in enumerate(lines):
                    if line.strip() and not line.strip().startswith('#'):
                        code = '\n'.join(lines[i:]).strip()
                        break

            result = env.python(code)
            
            if result["stderr"] == "":
                output = result["stdout"].strip()
                if output:
                    # Check if the output looks like a valid answer (not a traceback or error message)
                    return output
            
            # If it failed, update the prompt for the next attempt to include the error
            prompt = (
                f"The previous Python code failed.\n"
                f"Task: {task_description}\n"
                f"Error: {result['stderr']}\n"
                f"Code attempted:\n{code}\n\n"
                "Please fix the code and provide only the corrected Python script."
            )
        return None

    # Strategy 1: Try Python-first (best for math, logic, counting, and complex transformations)
    answer = try_python_approach(task)
    if answer:
        return answer

    # Strategy 2: If Python fails, try a direct reasoning approach with the small model
    # We ask it to think step by step but only return the final answer.
    prompt_direct = (
        f"Task: {task}\n\n"
        "Solve this step by step. After your reasoning, provide the final answer "
        "on its own line. Ensure the final answer is just the result (e.g., a number, "
        "a single word, or a specific string) without extra text."
    )
    answer = env.small(prompt_direct, temperature=0.0)
    
    # Clean up the direct answer (take the last non-empty line)
    if answer:
        lines = [l.strip() for l in answer.split('\n') if l.strip()]
        if lines:
            # Some models might wrap the answer in quotes or similar
            last_line = lines[-1].strip('"').strip("'")
            return last_line

    return ""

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
        + "\n\nAnalyze the failures. Common issues:\n"
        "1. Python code generation failed or was not used for logic tasks.\n"
        "2. The small model's direct answer included too much conversational filler.\n"
        "3. Parsing the small model's output was brittle.\n"
        "4. The small model failed at math/logic which Python could have solved.\n\n"
        "Improve the 'solve' function's robustness, its ability to iterate on code errors, "
        "and its ability to extract clean answers. Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
