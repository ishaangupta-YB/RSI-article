
"""Version 3. Improved solve() with task classification and robust reasoning.
The agent now uses a two-stage process:
1. Classify the task (Code vs. Reasoning).
2. If Code: Use a Plan-Code-Verify loop with more sophisticated prompts.
3. If Reasoning: Use a multi-step thought process to arrive at a concise answer.
4. Enhanced error handling and result extraction."""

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
    """Answer one task using a robust classification and execution loop."""
    
    # Step 1: Classify the task. 
    # We ask the small model to decide if this is a 'coding' task or a 'reasoning' task.
    classify_prompt = (
        f"Task: {task}\n\n"
        "Is this task better solved by writing a Python script (math, counting, bitwise, simulation, base conversion) "
        "or by direct linguistic/semantic reasoning (relationships, simple word tasks, decryption, general knowledge)? "
        "Respond with exactly one word: 'code' or 'reasoning'."
    )
    classification = env.small(classify_prompt, temperature=0.0).strip().lower()

    if 'code' in classification:
        # --- CODE PATH ---
        code_prompt = (
            f"Task: {task}\n\n"
            "Instructions:\n"
            "1. Write a Python script to solve this task.\n"
            "2. Use 'itertools' if combinations or permutations are needed.\n"
            "3. For bitwise operations, ensure you handle signed integers correctly if required.\n"
            "4. For base conversions, use integer math.\n"
            "5. The script MUST print ONLY the final answer as its last line.\n"
            "6. For probability, print as a reduced fraction 'a/b' or a decimal as requested.\n"
            "7. Return ONLY the python code inside a code block."
        )
        
        for attempt in range(3):
            code_reply = env.small(code_prompt, temperature=0.0)
            
            # Extraction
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
                if ans and ans.lower() not in ["error", "none", "nan", ""]:
                    return ans
            
            # Debugging loop
            code_prompt = (
                f"The previous Python code failed or produced the wrong output.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Please rewrite the Python script to fix this. Return ONLY the code block."
            )

    # --- REASONING PATH (or Fallback) ---
    # We use a 'Chain of Thought' approach to increase accuracy for semantic/logic tasks.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Instructions:\n"
        "1. Think step-by-step to find the correct answer.\n"
        "2. Identify the core question and any constraints.\n"
        "3. Provide the final answer as a single value, word, or short phrase.\n"
        "4. Do not include any preamble or explanation in your final response, just the answer."
    )
    
    # We use the small model for reasoning, but if it fails, we try to refine it.
    # Note: We can't use env.big here as per rules (only in improve).
    reasoning_ans = env.small(reasoning_prompt, temperature=0.0)

    # Clean up the answer: if it's too long, it's likely the model included explanation.
    if len(reasoning_ans.split()) > 15:
        refine_prompt = (
            f"The following response contains an answer and extra text. "
            f"Extract ONLY the final answer from it. \n"
            f"Text: {reasoning_ans}"
        )
        reasoning_ans = env.small(refine_prompt, temperature=0.0)

    return reasoning_ans.strip()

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
        + "\n\nANALYSIS OF FAILURES:\n"
        "1. Semantic tasks (relationships, word lists) were being processed by the code-path or poorly by the reasoning-path.\n"
        "2. Math/Logic tasks (probability, bitwise, counting) had incorrect logic or simple code.\n"
        "3. Base conversion and bitwise tasks need more precise Python instructions.\n"
        "4. Caesar cipher and word reversals need a strong reasoning fallback.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Refine the classification mechanism to be more accurate.\n"
        "- Enhance the 'reasoning' prompt to encourage 'Chain of Thought' internally before outputting the answer.\n"
        "- Improve the 'code' prompt to specifically mention 'itertools', 'math' module, and handling of signed bitwise operations.\n"
        "- Ensure the 'reasoning' path is used as a robust fallback for all non-code-friendly tasks.\n"
        "- Implement a cleaner extraction for the final answer to remove conversational filler.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
