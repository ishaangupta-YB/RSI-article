
"""Version 3. Improved solve() with task classification and robust logic."""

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
    """Answer one task using a multi-stage approach: classification, then execution."""
    
    # Step 0: Classify the task to decide the best strategy.
    # We ask the small model to categorize the task.
    classify_prompt = (
        f"Classify this task into one of these categories: 'MATH_CODE', 'SEMANTIC', 'STRING_MANIP'.\n"
        f"Task: {task}\n"
        "Respond with ONLY the category name."
    )
    category = env.small(classify_prompt, temperature=0.0).strip().upper()

    # Step 1: Strategy based on classification
    
    # --- MATH/LOGIC/COMPUTATION STRATEGY ---
    if "MATH" in category or any(word in task.lower() for word in ["how many", "probability", "dice", "calculate", "convert", "sum", "total"]):
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve this. Use 'itertools' for combinations/permutations if needed.\n"
            "2. For math/probability, simulate or use exact counting.\n"
            "3. For base conversion, use int(val, base) and hex() or custom logic.\n"
            "4. The script MUST print ONLY the final answer as the last line.\n"
            "5. If the answer is a fraction, print it as 'numerator/denominator'.\n"
            "6. If the answer is a number, print the number (no units).\n"
            "Return ONLY the python code inside a code block."
        )
        
        for attempt in range(3):
            code_reply = env.small(code_prompt, temperature=0.0)
            code = ""
            if "```python" in code_reply:
                code = code_reply.split("```python")[1].split("```")[0].strip()
            elif "```" in code_reply:
                code = code_reply.split("```")[1].split("```")[0].strip()
            else:
                code = code_reply.strip()
            
            if not code: continue

            result = env.python(code)
            if not result["stderr"]:
                ans = result["stdout"].strip()
                if ans and ans.lower() not in ["error", "none", "nan", ""]:
                    # Clean up potential list formatting from bad code
                    if ans.startswith("[") and ans.endswith("]"):
                        ans = ans.strip("[]").replace("'", "").replace('"', "")
                    return ans
            
            code_prompt = (
                f"The previous Python code failed or gave an incorrect result.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Please rewrite the Python script to fix this. Return ONLY the code block."
            )

    # --- STRING MANIPULATION / CIPHER STRATEGY ---
    elif "STRING" in category or any(word in task.lower() for word in ["reverse", "cipher", "decrypt", "binary", "string"]):
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to process the string or cipher.\n"
            "2. For Caesar ciphers, try all 26 shifts.\n"
            "3. For binary swaps, simulate the process or use logic.\n"
            "4. The script MUST print ONLY the final answer as the last line.\n"
            "Return ONLY the python code inside a code block."
        )
        for attempt in range(2):
            code_reply = env.small(code_prompt, temperature=0.0)
            code = ""
            if "```python" in code_reply:
                code = code_reply.split("```python")[1].split("```")[0].strip()
            elif "```" in code_reply:
                code = code_reply.split("```")[1].split("```")[0].strip()
            else:
                code = code_reply.strip()
            if not code: continue
            result = env.python(code)
            if not result["stderr"]:
                ans = result["stdout"].strip()
                if ans: return ans
            code_prompt = f"Fix this code for task: {task}. Error: {result['stderr']}. Return ONLY code block."

    # --- SEMANTIC / RELATIONSHIP / GENERAL STRATEGY ---
    # If it's semantic, or if code failed, use reasoning.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer. Be extremely concise. "
        "If it's a relationship, give one word. If it's a list, follow the format. "
        "Do not include explanations."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Clean up fallback
    if len(fallback_ans.split()) > 15:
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
        "3. The agent failed bitwise/binary tasks because the logic was incorrect.\n"
        "4. The agent failed string formatting (e.g., list output format).\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Use task classification (MATH, SEMANTIC, STRING) to route the task.\n"
        "- Improve the prompt for Python generation to handle specific math/string edge cases.\n"
        "- Ensure the string manipulation logic includes Caesar cipher attempts and binary swap logic.\n"
        "- Ensure the fallback is used for semantic questions like 'How is Sky related to Theodore?'.\n"
        "- For list tasks, ensure the Python script prints the exact format requested (e.g., 'word, word').\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
