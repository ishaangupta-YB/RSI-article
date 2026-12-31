
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # The instructions say the reply should be in a specific fence.
    # We search for the start of the fence and then the end.
    idx_start = reply.find(f"{FENCE}python")
    if idx_start == -1:
        # Fallback: maybe the model didn't use the fence exactly as requested or used just backticks
        idx_start = reply.find("```python")
    
    if idx_start == -1:
        raise ValueError("no code block found")

    end_idx = reply.find(f"{FENCE}")
    if end_idx == -1 and f"```" in reply:
        # If the closing fence doesn't match the start, find any closing fence
        temp_end = reply.find("```", idx_start)
        if temp_end != -1:
            end_idx = temp_end
        else:
            raise ValueError("no closing code block found")
            
    # Adjust end_idx to be the start of the newline after the fence
    if end_idx != -1:
        end_idx = end_idx + len(f"{FENCE}")
    
    code = reply[idx_start:end_idx]
    
    if not code.strip():
        raise ValueError("empty code block")
    
    # Try to compile to ensure it's valid Python and has the required functions
    try:
        compile(code, "agent.py", "exec")
    except SyntaxError:
        raise ValueError("invalid python syntax")
        
    if "def solve" not in code or "def improve" not in code:
        raise ValueError("missing solve or improve function")
        
    return code


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Step 1: Analyze the task to determine the strategy.
    # We use the small model to perform the analysis because it's fast and decent at logic.
    # We limit calls to 3.
    
    analysis_prompt = f"""
Analyze the following task and determine the best approach to solve it using only Python standard library.
Task:
{task}

Output strictly one line: "STRATEGY: <brief description of the strategy>"
Do not output the answer yet.
"""
    
    strategy_response = env.small(analysis_prompt, max_tokens=200)
    strategy = strategy_response.split("STRATEGY:")[1].strip() if "STRATEGY:" in strategy_response else "unknown"
    
    # Step 2: Generate the solution code.
    # We ask the small model to write the Python code.
    code_prompt = f"""
Write a Python program that solves the following task. 
The program must define a function solve(task, env) that returns the answer as a string.
Use only the Python standard library.
Task:
{task}

Strategy to use:
{strategy}

Output the code ONLY inside a ```python code block. Do not include any text outside the code block.
"""
    
    code_response = env.small(code_prompt, max_tokens=300)
    
    # Step 3: Extract the code from the response.
    # Since the prompt asked for a code block, we try to extract it.
    # We look for the fence pattern defined in the global FENCE variable.
    # If that fails, we look for standard markdown fences.
    
    found_code = None
    
    # Try the specific fence used in the system
    start_idx = code_response.find(f"{FENCE}python")
    if start_idx != -1:
        end_idx = code_response.find(f"{FENCE}", start_idx + len(f"{FENCE}python"))
        if end_idx != -1:
            found_code = code_response[start_idx:end_idx]
    
    if found_code is None:
        # Fallback: look for standard ```python
        start_idx = code_response.find("```python")
        if start_idx != -1:
            end_idx = code_response.find("```", start_idx + len("```python"))
            if end_idx != -1:
                found_code = code_response[start_idx:end_idx]
    
    if found_code is None:
        # Last resort: take everything after a hint or just the whole response if it looks like code
        # But better to fail gracefully or try to parse.
        # Let's try to find any triple backticks.
        import re
        match = re.search(r'```(?:python)?\s*\n(.*?)\n```', code_response, re.DOTALL)
        if match:
            found_code = match.group(1)
            
    if found_code is None:
        # If extraction fails, we might just return the raw response hoping the model didn't wrap it
        # But the prompt asked for a block. If no block, maybe the model just gave text.
        # Let's try to find the last newline that separates code from explanation if any.
        # For now, if we can't extract, we try running the whole response as python (might fail)
        # or just return the response.
        # Given the constraints, let's assume if extraction fails, the model output was clean text.
        found_code = code_response.replace("STRATEGY: ", "").strip()

    # Step 4: Execute the code to get the answer.
    # We need to execute `solve(task, env)` within the context of the generated code.
    # We cannot import the generated module easily without file I/O, so we exec it.
    # We need to capture the global 'solve' function defined in the snippet.
    
    exec_globals = {}
    try:
        exec(found_code, exec_globals)
        
        # Check if 'solve' was defined
        if "solve" in exec_globals:
            func = exec_globals["solve"]
            # Call the function with the current task and env
            # We must ensure the function signature matches: solve(task, env)
            # We can call it directly.
            
            # Note: The generated code might define 'solve' but 'env' is not passed unless we do it right.
            # The prompt asked for "def solve(task, env)".
            # We call it:
            result = func(task, env)
            return result
        else:
            # Fallback: Maybe the variable name is different or it's in locals
            # Or the model wrote a script that calculates and prints.
            # Let's try to find a function named 'solve' or 'main'
            for name, obj in list(exec_globals.items()) + list(locals().items()):
                if callable(obj) and (name == "solve" or name == "main"):
                    try:
                        if name == "solve":
                            return obj(task, env)
                        elif name == "main":
                            # Try calling main()
                            obj()
                            return "Answer not found in main output"
                    except Exception:
                        pass
            
            # If all else fails, try to print the answer from the script execution
            # We need to run it again and capture stdout? No, we already captured exec context.
            # Let's return the last line of the code as a guess? No.
            # Let's return a placeholder error.
            return "Error: Could not extract answer"
            
    except Exception as e:
        # If execution fails, maybe the code had a syntax error or logic error.
        # We return the error message or try to fix?
        # With limited calls, we can't iterate much.
        # Let's try to return the raw output of the failed exec if possible, or just the error.
        return f"Execution failed: {str(e)}"


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    # Analyze the report to understand what went wrong.
    # We need to construct a prompt for the big model.
    
    # Filter wrong answers
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # If no wrong answers, still generate an improvement (e.g., adding more robust extraction)
    if not wrong:
        cases_text = "No specific failures reported, but optimization is needed."
    else:
        cases_text = "\n\n".join(
            f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\nERROR: {r.get('error', 'N/A')}" 
            for r in wrong[:4]
        )
    
    # Construct the prompt
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. \n"
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nTASKS YOU GOT WRONG:\n" + cases_text
        + "\n\nINSTRUCTIONS:\n"
        "1. Analyze the errors. The small model is unreliable at math and spelling but okay at logic/code.\n"
        "2. In solve():\n"
        "   - First, analyze the task type (math, string manipulation, logic, etc.) using the small model.\n"
        "   - Based on the analysis, generate specific Python code to solve it.\n"
        "   - Use the small model to generate the code.\n"
        "   - Use regex or string parsing to extract the code from the small model's response (look for ```python blocks).\n"
        "   - Compile and execute the generated code to get the final answer.\n"
        "3. In improve():\n"
        "   - You have a budget of 3 calls to the big model.\n"
        "   - Write a highly optimized, robust version of the agent.\n"
        "   - Ensure the extraction logic is very robust against different formatting.\n"
        "   - Ensure the code generation prompt is precise.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    response = env.big(prompt)
    return extract(response)
