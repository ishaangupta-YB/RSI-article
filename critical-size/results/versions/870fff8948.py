"""Version 3: Enhanced solve() with multi-modal strategy, improved code extraction, and robust reasoning fallbacks."""

FENCE = "`" * 3

def extract(reply):
    """Extracts the code block from a reply. Handles various markdown styles."""
    # Try to find python code block
    if "```python" in reply:
        return reply.split("```python")[1].split("```")[0].strip()
    # Try to find any code block
    elif "```" in reply:
        return reply.split("```")[1].split("```")[0].strip()
    # Fallback to whole reply if no fences found
    return reply.strip()

def solve(task, env):
    """
    Improved solve() using a tiered strategy:
    1. Python Execution: For math, logic, counting, and data manipulation.
    2. Chain of Thought (CoT): For reasoning, relationships, and complex logic.
    3. Direct Extraction: For simple queries.
    """

    def try_python(task_desc, system_msg):
        """Attempts to solve via code with an iterative refinement loop."""
        prompt = (
            f"Task: {task_desc}\n\n"
            "Write a Python script to solve this. "
            "Requirements:\n"
            "- Print ONLY the final answer (no extra text, no explanations).\n"
            "- Use standard libraries only.\n"
            "- For math, use precise arithmetic.\n"
            "- For string tasks, use string methods.\n"
            "- If the answer is a list, print it as a list."
        )
        
        res = env.small(prompt, system=system_msg)
        code = extract(res)

        # If the model provided a direct answer instead of code
        if "import " not in code and "def " not in code and "print(" not in code:
            # Check if it's actually code (e.g., just a variable) or a direct answer
            if len(code.split()) > 50 or any(x in code for x in ["+", "-", "*", "/", "=", "[", "{"]):
                pass # Might be code
            else:
                return None, code # Likely a direct answer

        for attempt in range(3):
            run_res = env.python(code)
            # Success if there is stdout and no stderr
            if run_res["stdout"].strip() and not run_res["stderr"]:
                return code, run_res["stdout"].strip()
            
            # Refinement
            error_msg = run_res["stderr"] if run_res["stderr"] else "No output produced."
            prompt = (
                f"Your Python code failed.\n"
                f"Task: {task_desc}\n"
                f"Code:\n{code}\n"
                f"Error: {error_msg}\n\n"
                "Fix the code. Ensure it prints ONLY the final result. Return only the code."
            )
            res = env.small(prompt, system=system_msg)
            code = extract(res)
            
        return None, None

    # --- STRATEGY 1: CODE-FIRST (Math, Logic, Counting, Conversions, Reversal) ---
    system_code = (
        "You are an expert Python programmer. Your goal is to write a script that "
        "calculates the exact answer to the user's task. The script must print "
        "only the final answer and nothing else. No conversational text."
    )
    code_used, result = try_python(task, system_code)
    if result:
        # Clean up potential artifacts like quotes or extra whitespace
        return result.strip().strip("'").strip('"')

    # --- STRATEGY 2: CHAIN OF THOUGHT (Relationships, Riddles, Complex Reasoning) ---
    # If code fails, the task is likely semantic/linguistic.
    system_reason = (
        "You are a highly intelligent reasoning engine. Solve the task by thinking "
        "step-by-step. Break down the logic, verify each step, and then provide "
        "the final answer in the exact format requested."
    )
    prompt_reason = (
        f"Task: {task}\n\n"
        "Instructions:\n"
        "1. Analyze the task carefully.\n"
        "2. Show your step-by-step reasoning.\n"
        "3. Provide the final answer at the very end, clearly labeled as 'FINAL ANSWER: [answer]'."
    )
    
    res_reason = env.small(prompt_reason, system=system_reason)
    
    # Look for the 'FINAL ANSWER:' marker
    if "FINAL ANSWER:" in res_reason.upper():
        parts = res_reason.upper().split("FINAL ANSWER:")
        # Get the part after the marker, but use the original casing from 'res_reason'
        # We find the index of the marker in the original string to preserve case
        marker_idx = res_reason.upper().find("FINAL ANSWER:")
        answer_part = res_reason[marker_idx + len("FINAL ANSWER:"):].strip()
        # Remove trailing punctuation if any
        if answer_part.endswith('.') and len(answer_part) > 1:
            answer_part = answer_part[:-1]
        return answer_part

    # --- STRATEGY 3: DIRECT (Last Resort) ---
    # If everything else fails, ask the small model directly for the answer.
    return env.small(f"Task: {task}\nProvide only the final answer.", max_tokens=100).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["got"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The next version will be tested on new tasks. Improve the general intelligence of the agent.\n"
        "Current Score: " + str(report["score"]) + "\n\n"
        "Failures:\n" + cases + "\n\n"
        "Analysis of failures:\n"
        "- Code execution might have returned the code itself instead of the output.\n"
        "- Reasoning tasks might have failed to find the 'Final Answer' marker.\n"
        "- String/List formatting requirements might have been missed.\n\n"
        "Improve the `solve` function. Consider: \n"
        "1. Stricter code extraction and result cleaning.\n"
        "2. Better detection of whether the model returned code or a direct answer.\n"
        "3. More robust 'Final Answer' parsing.\n"
        "4. Refining the prompts to ensure the model follows formatting strictly.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    new_source = env.big(prompt)
    return extract(new_source)