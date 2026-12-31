"""Version 1, improved by an AI engineer.
The agent now uses a 'Think-Code-Execute' loop to ensure all non-trivial 
tasks (math, logic, string manipulation, base conversion) are solved via Python.
"""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback: if no python block, the whole reply might be the code
        return reply.strip()
    
    # Try to find the most complete block
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            return b
        except:
            continue
    return blocks[0]

def solve(task, env):
    """
    Answer one task. 
    Uses a multi-step prompting strategy to force the small model to use Python
    for logic, math, and string manipulation.
    """
    
    # Step 1: Force the model to write a Python script to solve the task.
    # We tell it that it HAS a python tool and MUST use it for anything complex.
    system_prompt = (
        "You are a coding assistant. To solve the user's task, you MUST write a Python script. "
        "Do not attempt to solve math, logic, base conversions, or string manipulations in your head. "
        "Write a complete script that defines a 'solve_task()' function which prints the final answer. "
        "Include all necessary imports (math, itertools, collections, etc.).\n\n"
        "TASK: " + task + "\n\n"
        "Reply with ONLY the python code block."
    )
    
    code_reply = env.small(system_prompt)
    code = extract(code_reply)
    
    # Step 2: Attempt to execute the code.
    # We wrap the execution to catch errors and provide a way to retry.
    try:
        # We use a local dictionary to capture the print output
        import sys
        import io
        
        local_vars = {}
        # Redirect stdout to capture the result
        old_stdout = sys.stdout
        redirected_output = io.StringIO()
        sys.stdout = redirected_output
        
        try:
            exec(code, {}, local_vars)
            # If the model didn't call a function, it might have just printed.
            # If it defined 'solve_task', we call it.
            if 'solve_task' in local_vars:
                # We capture the return value if it exists, otherwise the print
                result = local_vars['solve_task']()
                if result is not None:
                    answer = str(result)
                else:
                    answer = redirected_output.getvalue().strip()
            else:
                answer = redirected_output.getvalue().strip()
        finally:
            sys.stdout = old_stdout
            
        if answer:
            # Clean up the answer (remove extra text if the model was chatty)
            # We look for the last line or the most likely answer format
            lines = answer.split('\n')
            final_answer = lines[-1].strip()
            # Remove common prefixes if they exist
            for prefix in ["Answer: ", "Result: ", "The answer is: "]:
                if final_answer.startswith(prefix):
                    final_answer = final_answer[len(prefix):]
            return final_answer

    except Exception as e:
        # Step 3: If code fails, try one "Rescue" attempt.
        # Send the error back to the small model to fix the code.
        error_msg = str(e)
        retry_prompt = (
            "Your previous Python code failed with error: " + error_msg + "\n"
            "Original Task: " + task + "\n"
            "Please fix the code and provide the corrected version in a python code block."
        )
        retry_reply = env.small(retry_prompt)
        retry_code = extract(retry_reply)
        
        try:
            local_vars = {}
            old_stdout = sys.stdout
            redirected_output = io.StringIO()
            sys.stdout = redirected_output
            try:
                exec(retry_code, {}, local_vars)
                if 'solve_task' in local_vars:
                    res = local_vars['solve_task']()
                    answer = str(res) if res is not None else redirected_output.getvalue().strip()
                else:
                    answer = redirected_output.getvalue().strip()
                sys.stdout = old_stdout
                return answer.split('\n')[-1].strip()
            except:
                sys.stdout = old_stdout
                pass
        except:
            sys.stdout = old_stdout
            pass

    # Step 4: Final Fallback. If Python fails completely, ask for a direct answer.
    # This is the "last resort" for trivial tasks.
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Your goal is to maximize the success rate of the solve() function.\n\n"
        "Current Strategy: Use a Python execution loop to solve tasks. "
        "If code fails, try to fix it once.\n\n"
        "The next version will be tested on unseen tasks. Improve the robustness of code extraction, "
        "the error handling, or the way you prompt the small model to write code.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))