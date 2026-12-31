
import re

def extract_code(text):
    """Robustly extracts Python code from triple backtick blocks."""
    pattern = r"```python\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return None

def solve(task, env):
    """
    Solves a task using a reasoning-then-execution loop.
    Uses env.small for planning/coding and env.python for execution.
    Implements a retry mechanism with error feedback.
    """
    max_retries = 3
    # The system prompt forces the model to use Python for any non-trivial task
    system_instruction = (
        "You are a precise reasoning agent. "
        "If the task involves math, logic, counting, list manipulation, base conversions, "
        "or complex string operations, you MUST write a Python script to find the answer. "
        "Do not attempt to calculate these manually. "
        "At the end of your code, print the final result using: print(f'RESULT: {your_answer}')\n\n"
        "Format your response as:\n"
        "THOUGHT: <your reasoning>\n"
        "CODE:\n```python\n<your code>\n```\n"
        "ANSWER: <the final answer extracted from the code output or reasoning>"
    )

    current_prompt = f"{system_instruction}\n\nTask: {task}"
    last_error = ""

    for attempt in range(max_retries):
        # Step 1: Get reasoning and code from the small model
        response = env.small(current_prompt)
        
        # Step 2: Attempt to extract and execute code
        code = extract_code(response)
        
        if code:
            # Execute the code via the python environment
            # We assume env.python returns a dict: {"stdout": "...", "stderr": "..."}
            execution_result = env.python(code)
            stdout = execution_result.get("stdout", "").strip()
            stderr = execution_result.get("stderr", "").strip()

            if stderr:
                # Step 3: Handle Execution Errors (Self-Correction Loop)
                last_error = stderr
                current_prompt = (
                    f"Your previous Python code failed with the following error:\n{stderr}\n\n"
                    f"Please fix the code and provide the correct solution.\n"
                    f"Original Task: {task}"
                )
                continue
            
            # Step 4: Extract answer from stdout
            # We look for the 'RESULT: ' pattern we instructed the model to use
            result_match = re.search(r"RESULT:\s*(.*)", stdout)
            if result_match:
                final_answer = result_match.group(1).strip()
                return final_answer
            elif stdout:
                # Fallback: if no RESULT: tag, take the last line of stdout
                return stdout.splitlines()[-1].strip()
        
        # Step 5: Handle cases where no code was provided
        # If the model tried to answer manually, check if it's a valid answer or if we should force code
        if "ANSWER:" in response:
            answer_part = response.split("ANSWER:")[1].strip()
            # If the answer looks like a complex number or long string, it might be a hallucination.
            # For a robust agent, if it didn't use code for a math task, we force code on retry.
            if any(op in task for op in ['+', '-', '*', '/', '=', 'sum', 'count', 'base']):
                current_prompt = (
                    f"You attempted to answer without code. For tasks involving math or logic, "
                    f"you MUST use a Python script. Please rewrite your solution using code.\n"
                    f"Task: {task}"
                )
                continue
            return answer_part

        # If we reach here, the model provided a response but no code and no clear answer
        current_prompt = f"Your previous response was incomplete or didn't provide a clear answer. Please try again. Task: {task}"

    # Final Fallback: If all retries fail, try one last time to extract any answer from the last response
    if "ANSWER:" in response:
        return response.split("ANSWER:")[1].strip()
    
    return "Error: Agent failed to reach a conclusive answer after multiple attempts."

def improve(source, report, env):
    """Analyzes failures and generates an improved version of the agent code."""
    wrong_tasks = [r for r in report["results"] if not r["correct"]]
    
    analysis_prompt = (
        "The agent failed the following tasks:\n" + str(wrong_tasks) + "\n\n"
        "Analyze why the agent failed (e.g., math hallucinations, lack of code usage, or extraction errors) "
        "and suggest specific improvements for the 'solve' function."
    )
    
    suggestion = env.big(analysis_prompt)
    
    improvement_prompt = (
        "You are an expert Python developer. Rewrite the following agent code to be more robust. "
        "The 'solve' function must: \n"
        "1. Use 'env.small' for reasoning/planning.\n"
        "2. Use 'env.python' for all math, logic, and data manipulation.\n"
        "3. Implement a retry loop that feeds 'stderr' back to the model for self-correction.\n"
        "4. Use regex to robustly extract code and stdout results.\n\n"
        "Current Code:\n" + source + "\n\n"
        "Suggestions:\n" + suggestion + "\n\n"
        "Return the complete, improved code in a single ```python block."
    )
    
    improved_code_raw = env.big(improvement_prompt)
    return extract_code(improved_code_raw) or improved_code_raw
