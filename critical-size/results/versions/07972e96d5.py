
"""Version 2. Improved solve() with a multi-step reasoning loop.
The agent now uses a 'Plan-Code-Verify' loop. It first asks the small model to 
think step-by-step, then generates code, and if the code fails or seems 
incorrect, it attempts to debug or re-solve. It also includes a direct 
fallback for non-computational tasks."""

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
    """Answer one task using a robust execution loop."""
    
    # Step 1: Try to solve via Python Code Generation (for math, logic, counting, etc.)
    # We use a more structured prompt to encourage reasoning before coding.
    code_prompt = (
        f"Task: {task}\n\n"
        "Instructions:\n"
        "1. Analyze the task carefully.\n"
        "2. Write a Python script to solve it. For math/probability, use loops or combinatorics.\n"
        "3. For counting/logic, simulate the process.\n"
        "4. The script MUST print ONLY the final answer as the last line (e.g., print(result)).\n"
        "5. If the answer is a fraction, print it as 'numerator/denominator'.\n"
        "6. If the answer is a single word, print just that word.\n"
        "Return ONLY the python code inside a code block."
    )
    
    # We allow up to 3 attempts to generate and run code to fix errors.
    for attempt in range(3):
        code_reply = env.small(code_prompt, temperature=0.0)
        
        # Extraction logic
        code = ""
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in code_reply:
            code = code_reply.split("```")[1].split("```")[0].strip()
        else:
            code = code_reply.strip()
            
        if not code:
            continue

        result = env.python(code)
        
        if not result["stderr"]:
            ans = result["stdout"].strip()
            if ans:
                # Basic verification: if the small model's code outputted 
                # something obviously wrong like "Error" or "None", we retry.
                if ans.lower() not in ["error", "none", "nan", ""]:
                    return ans
        
        # If we are here, code failed. Update prompt to include error for next attempt.
        code_prompt = (
            f"The previous Python code failed or gave an incorrect result.\n"
            f"Task: {task}\n"
            f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
            f"Please rewrite the Python script to fix this. Return ONLY the code block."
        )

    # Step 2: Fallback to direct reasoning if code generation fails.
    # This is crucial for semantic tasks (like the "husband" question).
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer as a single word or a simple value. "
        "Do not include any explanations or extra text."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Final attempt: If the fallback is too long, try to clean it.
    if len(fallback_ans.split()) > 10:
        fallback_ans = env.small(f"Extract only the final answer from this text: '{fallback_ans}'", temperature=0.0)

    return fallback_ans.strip()

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The goal is to maximize the score on various tasks including math, logic, and semantics.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nANALYSIS:\n"
        "1. The agent failed semantic questions (e.g., 'husband') because it tried to use Python.\n"
        "2. The agent failed complex math (e.g., dice probability) because the code was too simple.\n"
        "3. The agent failed bitwise/binary tasks because the logic was incorrect.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Improve the 'solve' logic to distinguish between tasks that need Python (math/counting) and tasks that need direct answer (semantics).\n"
        "- Make the Python code generation more robust (e.g., using 'itertools' for combinations/permutations).\n"
        "- Enhance the extraction and error-handling loop.\n"
        "- Ensure the fallback mechanism is strong.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
