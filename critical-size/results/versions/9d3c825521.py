
"""Version 1. Improved solve() using a Python-based reasoning loop and improve() with better error analysis."""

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
    """Answer one task using a multi-step approach: thought, code, and final answer."""
    
    # Step 1: Initial attempt to reason or write code using the small model
    # We instruct the small model to think step-by-step or write a script.
    prompt = (
        "Task: " + task + "\n\n"
        "You have access to a Python interpreter. If the task involves math, logic, "
        "string manipulation, or complex reasoning, write a Python script to solve it. "
        "Otherwise, reason step-by-step.\n\n"
        "Format your response as:\n"
        "THOUGHT: <your reasoning>\n"
        "CODE:\n```python\n<your code>\n```\n"
        "ANSWER: <the final answer>"
    )
    
    response = env.small(prompt)
    
    # Try to extract code and run it
    if "```python" in response:
        try:
            code_block = response.split("```python")[1].split("```")[0].strip()
            # We wrap the code to capture the result easily
            wrapper = f"{code_block}\n\nprint(RESULT_START + str(result_val) + RESULT_END)"
            # Since we don't know the variable name, we'll look for the last printed value or a specific variable.
            # A better way: instruct the model to print the final answer.
            instr_code = code_block + "\nprint(f'FINAL_ANSWER_MARKER:{code_block.split()[-1] if code_block.split() else \"\"}')"
            # Actually, let's just ask it to print the answer clearly.
            
            # Revised strategy: 
            # 1. Ask for code.
            # 2. Run code.
            # 3. If code fails or doesn't output, try to extract answer from text.
            
            # Let's try a more robust extraction:
            import re
            code_match = re.search(r"```python\n(.*?)\n```", response, re.DOTALL)
            if code_match:
                code = code_match.group(1)
                # We append a print statement that is easy to catch
                exec_code = code + "\nprint('---OUTPUT_START---')" + "\n" + code.splitlines()[-1] if code.splitlines() else ""
                # Actually, let's just instruct the model to print the answer at the end.
                exec_code = code + "\nprint('FINAL_RESULT:', result)" if "result =" in code else code + "\nprint('FINAL_RESULT:', answer)" if "answer =" in code else code + "\nprint('FINAL_RESULT:', \"\"\" + str(locals().get('ans', locals().get('result', ''))) + \"\"\")"
                
                # Simplified: Just run the code and see what it prints.
                # We'll tell the model to print the answer as the very last thing.
                refined_code = code + "\nprint('ANS:', str(ans if 'ans' in locals() else (result if 'result' in locals() else ''))) " # This is a bit messy.
                
                # Let's use a cleaner approach:
                # Tell the model: "At the end of your code, print the answer as: print('ANSWER_HERE', answer_variable)"
                # For now, let's try to just execute the code and capture stdout.
                res = env.python(code)
                if res["stderr"] == "":
                    # Try to find the answer in stdout
                    # We'll assume the model is smart enough to print the answer.
                    # If it doesn't, we use the text.
                    stdout = res["stdout"].strip()
                    if stdout:
                        # If stdout looks like a single value, use it.
                        # We'll try to be clever.
                        return stdout.split('\n')[-1].replace('ANSWER_HERE', '').strip()
        except:
            pass

    # Step 2: If no code or code failed, try to extract answer from the text response
    if "ANSWER:" in response:
        return response.split("ANSWER:")[1].strip()
    
    # Fallback: just return the small model's response (it might have worked)
    return response.strip()


def improve(source, report, env):
    """Analyze failures and improve the reasoning/coding loop."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Analyze the errors
    analysis_prompt = (
        "The agent failed several tasks. Analyze the failures and suggest improvements for the 'solve' function.\n"
        "The current 'solve' function is too simple and doesn't reliably use the Python interpreter for math or complex logic.\n"
        "The 'small' model is unreliable at math and spelling, so we MUST use 'env.python' for any calculation or logic.\n\n"
        "FAILURES:\n" + str(wrong) + "\n\n"
        "Improve the 'solve' function to: \n"
        "1. Better detect if a task needs code.\n"
        "2. More robustly execute code and extract the printed result.\n"
        "3. Use a retry mechanism if the first attempt fails.\n"
    )
    
    improvement_suggestion = env.big(analysis_prompt)
    
    full_prompt = (
        "You are an expert Python developer. Rewrite the following agent code to be more robust. "
        "The 'solve' function is the most important. It must use 'env.small' to plan and 'env.python' to execute. "
        "If a task involves math, list manipulation, or logic, the agent SHOULD write a python script, run it, and return the output.\n\n"
        "Current Code:\n" + source + "\n\n"
        "Improvement Suggestions:\n" + improvement_suggestion + "\n\n"
        "Return the complete code in a single ```python block."
    )
    
    return extract(env.big(full_prompt))

