
"""Version 2. Robust Python-first agent with error recovery and iterative debugging."""

import re

def extract_code(text):
    """Extracts Python code from markdown blocks or raw text."""
    # Try to find content between ```python and ```
    pattern = r"```python\s*(.*?)\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    
    # Fallback: look for any ``` block
    pattern_any = r"```\s*(.*?)\s*```"
    match_any = re.search(pattern_any, text, re.DOTALL)
    if match_any:
        content = match_any.group(1).strip()
        if "def " in content or "print(" in content or "import " in content:
            return content
            
    # Fallback: if the whole response looks like code
    if "print(" in text or "import " in text:
        return text.strip()
    
    return None

def solve(task, env):
    """
    Solves tasks by prioritizing Python execution. 
    Implements a retry loop: 
    1. Initial attempt to write code.
    2. If code fails, attempt to fix the code using the error message.
    3. If code still fails, try a direct answer.
    """
    
    # --- STEP 1: Initial Code Generation ---
    prompt_code = (
        "Solve the following task by writing a complete, self-contained Python script. "
        "The script MUST print the final answer to stdout. "
        "Use only the standard library. "
        "For math/probability, use loops or math functions. "
        "For strings, use Python's string methods. "
        "For logic, simulate the process. "
        "Ensure the final print statement contains ONLY the answer.\n\n"
        f"TASK: {task}\n\n"
        "Provide your response in a markdown python block:\n"
        "```python\n"
        "# code here\n"
        "print(answer)\n"
        "```"
    )
    
    response = env.small(prompt_code)
    code = extract_code(response)
    
    if code:
        res = env.python(code)
        if res["stderr"] == "":
            ans = res["stdout"].strip()
            if ans:
                return ans

        # --- STEP 2: Error Recovery (Fixing the code) ---
        # If we have stderr, try to ask the small model to fix it.
        fix_prompt = (
            "The previous Python code failed with an error. "
            "Please fix the code so it solves the task correctly and prints only the answer.\n\n"
            f"TASK: {task}\n"
            f"ORIGINAL CODE:\n{code}\n"
            f"ERROR:\n{res['stderr']}\n\n"
            "Provide the corrected code in a markdown python block."
        )
        response = env.small(fix_prompt)
        code = extract_code(response)
        if code:
            res = env.python(code)
            if res["stderr"] == "":
                ans = res["stdout"].strip()
                if ans:
                    return ans

    # --- STEP 3: Fallback to Direct Answer ---
    # If Python fails, we ask for a direct answer, but we instruct the model 
    # to think step-by-step internally (though we only want the final answer).
    fallback_prompt = (
        "Solve this task. If it involves math, logic, or string manipulation, "
        "be extremely careful. Provide ONLY the final answer as a single string. "
        "Do not include explanations, labels, or extra text.\n\n"
        f"TASK: {task}"
    )
    
    # We use a second call to 'small' to try and get a clean answer
    ans = env.small(fallback_prompt).strip()
    
    # Clean up common conversational prefixes if the model ignores instructions
    ans = re.sub(r"^(The answer is|Result:|Answer:)\s*", "", ans, flags=re.IGNORECASE)
    # Remove trailing periods if it's a single word/number
    if len(ans.split()) == 1 and ans.endswith('.'):
        ans = ans[:-1]
        
    return ans

def improve(source, report, env):
    """Uses the big model to analyze failures and rewrite the agent."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    analysis = ""
    for r in wrong:
        analysis += f"\n- Task: {r['task']}\n  Expected: {r['expected']}\n  Got: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent uses a 'small' model and a 'python' tool. "
        "The small model is weak at math, logic, and spelling, but good at writing code.\n\n"
        "CRITICAL GOAL: Ensure the agent relies on Python for ANY task that isn't trivial. "
        "If a task is math, probability, string manipulation, or logic, the agent MUST use Python.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + analysis + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "IMPROVEMENT STRATEGIES:\n"
        "1. Improve the 'extract_code' logic to be more aggressive.\n"
        "2. Improve the 'solve' prompt to force the small model to write more robust code (e.g., using 'import itertools' or 'import math').\n"
        "3. Implement a retry loop that passes the 'stderr' back to the small model to fix the code.\n"
        "4. Ensure the fallback 'direct answer' is extremely clean.\n"
        "5. If the small model provides a long explanation instead of code, the agent should try to extract the answer or re-prompt.\n\n"
        "Return the complete new source code."
    )
    
    new_source = env.big(prompt)
    
    # Basic cleanup to ensure we return valid python code
    if "```python" in new_source:
        new_source = extract_code(new_source)
    elif "```" in new_source:
        # Try to find the first block if not explicitly 'python'
        parts = new_source.split("```")
        for p in parts:
            if "def solve" in p:
                new_source = p.strip()
                break
                
    return new_source
