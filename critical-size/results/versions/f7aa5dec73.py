
"""Version 2. Optimized for robust code extraction, precise Python modeling, and handling complex output formats."""

FENCE = "`" * 3

def extract_code(reply):
    """Robustly extracts Python code from a markdown-style reply."""
    if "```python" in reply:
        return reply.split("```python")[1].split("```")[0].strip()
    elif "```" in reply:
        return reply.split("```")[1].split("```")[0].strip()
    return reply.strip()

def solve(task, env):
    """
    Solves tasks by forcing the small model to write a Python script.
    The script is executed in env.python to ensure mathematical/logical accuracy.
    """
    
    # Strategy:
    # 1. Direct Code Generation: Instruct the model to write a complete, self-contained script.
    #    Emphasis on: modeling logic, using correct libraries (itertools, math, etc.),
    #    and handling specific formats (hex, fractions, base conversion).
    # 2. Execution & Verification: Run the code and check for stdout.
    # 3. Refinement: If stdout is empty or error occurs, try a more aggressive prompt.
    # 4. Fallback: If all else fails, ask for the answer directly.

    # Prompt 1: Comprehensive Instruction
    prompt_code = (
        f"Solve the following task by writing a Python script. "
        f"The script MUST print ONLY the final answer to stdout. "
        f"If the task requires specific formats (like hex with '0x', fractions, or base conversion), "
        f"ensure the script handles this (e.g., using hex(), or the fractions module).\n\n"
        f"TASK: {task}\n\n"
        f"Write your code inside a ```python block."
    )
    
    reply = env.small(prompt_code)
    code = extract_code(reply)
    
    # Attempt to run the code
    for _ in range(3): # Up to 3 attempts at running code
        try:
            res = env.python(code)
            if not res["stderr"] and res["stdout"].strip():
                # Success!
                ans = res["stdout"].strip()
                # Basic cleanup for common model noise in stdout
                if len(ans.split()) > 1 and "print(" not in code:
                    # If the model printed a sentence instead of just the answer, 
                    # try to extract the last word/number.
                    return ans.split()[-1].strip(".,")
                return ans
            
            # If it failed (stderr), try to ask for a fix
            if res["stderr"]:
                fix_prompt = (
                    f"Your previous Python code failed with error: {res['stderr']}\n"
                    f"Task: {task}\n"
                    f"Code: {code}\n"
                    f"Please provide a corrected version of the code in a ```python block."
                )
                reply = env.small(fix_prompt)
                code = extract_code(reply)
            else:
                # No stderr but no stdout, maybe it needs a print statement
                code += "\nprint(result) # or whatever the variable is"
                # This is a bit risky, let's just try a different prompt instead
                break
        except Exception:
            break

    # Prompt 2: More aggressive instruction for logic/math problems
    # Focus on "modeling" the problem.
    prompt_model = (
        f"The task is: {task}\n"
        f"Write a Python script that models this problem and prints the exact answer. "
        f"For example, if it's a probability problem, use the 'fractions' module. "
        f"If it's a base conversion, use 'int(val, base)' and 'format()'. "
        f"If it's a logic puzzle, simulate the scenario. "
        f"The output must be ONLY the final answer.\n\n"
        f"```python"
    )
    
    reply = env.small(prompt_model)
    code = extract_code(reply)
    
    try:
        res = env.python(code)
        if not res["stderr"] and res["stdout"].strip():
            return res["stdout"].strip()
    except Exception:
        pass

    # Final Fallback: Direct answer
    return env.small(f"Task: {task}\nProvide only the final answer.")


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = ""
    if wrong:
        cases = "\n".join([f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong])

    prompt = (
        "You are an agent that improves itself. Your goal is to maximize the score of solve(task, env).\n\n"
        "CONSTRAINTS:\n"
        "- solve() must use env.small (max 3 calls, 400 tokens each).\n"
        "- solve() can use env.python (max 6 runs, 4 seconds each).\n"
        "- env.small is weak at math/logic but okay at writing code.\n"
        "- env.python is perfect at math/logic/parsing.\n\n"
        "REPORTS:\n"
        f"Score: {report['score']}\n"
        f"Failures:\n{cases}\n\n"
        "OBSERVATIONS FROM FAILURES:\n"
        "1. Some tasks require specific formatting (hex, fractions, base conversion).\n"
        "2. Some tasks are logic puzzles that require simulation.\n"
        "3. The model might print extra text; the solver needs to be robust.\n"
        "4. The model might fail to use the correct Python module (e.g., 'fractions' for probabilities).\n\n"
        "INSTRUCTIONS:\n"
        "1. Refine the prompts to explicitly tell the small model to use modules like 'math', 'fractions', 'itertools', or 'collections'.\n"
        "2. Instruct the model to handle specific output formats (like '0x' for hex or 'a-z' for bases).\n"
        "3. Improve the code extraction and error recovery logic.\n"
        "4. Ensure the solver can handle cases where the model outputs a sentence instead of a single value.\n\n"
        "Return the complete new file in one ```python code block.\n\n"
        "YOUR CURRENT FILE:\n" + source
    )
    
    return extract_code(env.big(prompt))
