
"""Version 1, written by an expert AI agent developer. 
The agent uses a multi-step reasoning process: 
1. Attempt to solve via Python for math/logic/counting.
2. Attempt to solve via direct reasoning for linguistic/simple tasks.
3. Use robust extraction for the final answer."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback: search for any code block if the specific pattern fails
        import re
        blocks = re.findall(r"```(?:python)?\n(.*?)\n```", reply, re.DOTALL)
        if not blocks: raise ValueError("no file in the reply")
        blocks = blocks[::-1]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b: return b
        except: continue
    return blocks[0]


def solve(task, env):
    """Answer one task using a two-stage approach: Python first, then direct."""
    
    # Stage 1: Try to solve using Python for accuracy in math, counting, and logic
    python_prompt = (
        f"Solve this task by writing a Python script. The script should print the final answer. "
        f"Task: {task}\n\n"
        "Provide your solution in a code block starting with ```python."
    )
    
    try:
        python_reply = env.small(python_prompt)
        # Try to extract code from the small model's reply
        import re
        code_match = re.search(r"```python\n(.*?)\n```", python_reply, re.DOTALL)
        if code_match:
            code = code_match.group(1)
            # Execute the code in a controlled environment to get the output
            import sys
            from io import StringIO
            
            old_stdout = sys.stdout
            redirected_output = StringIO()
            sys.stdout = redirected_output
            try:
                # We use a local dict for execution to avoid polluting global namespace
                exec_globals = {}
                exec(code, exec_globals)
                sys.stdout = old_stdout
                result = redirected_output.getvalue().strip()
                if result:
                    # If the code printed something, that's likely our answer
                    # We return it, but we'll let the agent refine if it's wrong
                    # For now, we return the last line of output
                    return result.split('\n')[-1]
            except Exception:
                sys.stdout = old_stdout
    except Exception:
        pass

    # Stage 2: Direct reasoning if Python fails or is unavailable
    # We instruct the model to think step-by-step and then provide a clear FINAL_ANSWER
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Please solve this task. Show your reasoning step-by-step. "
        "At the end of your response, provide your final answer in this exact format: "
        "FINAL_ANSWER: <your_answer>"
    )
    
    reply = env.small(reasoning_prompt)
    
    # Extraction logic
    if "FINAL_ANSWER:" in reply:
        return reply.split("FINAL_ANSWER:")[-1].strip().strip('"').strip("'")
    
    # Fallback: just return the reply if no marker found
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI agent developer. You are improving a self-improving agent.\n"
        "The current version has a score of " + str(report["score"]) + ".\n\n"
        "ANALYSIS OF FAILURES:\n" + cases + "\n\n"
        "INSTRUCTIONS:\n"
        "1. The current `solve` function is too simple. It just asks the small model for the answer.\n"
        "2. Improve `solve` to use a 'Chain of Thought' or 'Python Tool' approach.\n"
        "3. For math, counting, and programming tasks, the agent should attempt to write and run Python code.\n"
        "4. For linguistic tasks (reversing strings, spelling), it should use careful reasoning.\n"
        "5. Improve the extraction logic to look for 'FINAL_ANSWER:' or the result of a print() statement.\n"
        "6. Ensure the `extract` function is robust to different markdown styles.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
