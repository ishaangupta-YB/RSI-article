
"""Version 3. Improved solve() with task classification and specialized handlers."""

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
    """Answer one task using a multi-strategy approach."""
    
    # Strategy 1: Quick Semantic/Logic Check
    # If the task looks like a simple linguistic or semantic question, 
    # don't waste Python attempts.
    semantic_indicators = ["who is", "what is", "relationship", "spell", "reverse", "how many sisters", "how many brothers"]
    is_semantic = any(ind in task.lower() for ind in semantic_indicators)
    
    # Strategy 2: Python Code Generation (Math, Counting, Logic, Base Conversion, Cipher)
    # We use a more structured prompt to encourage reasoning before coding.
    code_prompt = (
        f"Task: {task}\n\n"
        "Instructions:\n"
        "1. Analyze the task carefully.\n"
        "2. Write a Python script to solve it.\n"
        "3. For math/probability, use loops, itertools, or combinatorics.\n"
        "4. For base conversion, use int(val, base) and custom conversion logic.\n"
        "5. For ciphers, implement the shift/mapping logic.\n"
        "6. For counting animals/legs, define a dictionary or list of counts.\n"
        "7. The script MUST print ONLY the final answer as the last line (e.g., print(result)).\n"
        "8. If the answer is a fraction, print it as 'numerator/denominator'.\n"
        "9. If the answer is a single word or list, print it as requested.\n"
        "Return ONLY the python code inside a code block."
    )
    
    # Attempt Python-based solving
    # We only skip Python if it's highly likely to be a pure semantic/linguistic task.
    if not is_semantic or "count" in task.lower() or "math" in task.lower() or "base" in task.lower() or "cipher" in task.lower():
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
                if ans and ans.lower() not in ["error", "none", "nan", ""]:
                    # Clean up common extra quotes or newlines
                    ans = ans.strip('"').strip("'").strip()
                    return ans
            
            # If code failed, update prompt
            code_prompt = (
                f"The previous Python code failed or gave an incorrect result.\n"
                f"Task: {task}\n"
                f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
                f"Please rewrite the Python script to fix this. Return ONLY the code block."
            )

    # Strategy 3: Fallback to Direct Reasoning (for semantics or if Python fails)
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer as a single word, a simple value, or the exact requested string. "
        "Do not include any explanations, conversational filler, or extra text. "
        "Just the answer."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Clean up the fallback answer
    # If the model provides a long sentence, try to extract the core answer.
    if len(fallback_ans.split()) > 15:
        fallback_ans = env.small(f"Extract only the final answer from this text: '{fallback_ans}'", temperature=0.0)

    return fallback_ans.strip().strip('"').strip("'")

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
        "- Caesar Cipher: The model likely failed to recognize it was a cipher task or the code was wrong.\n"
        "- Counting Legs: The model likely didn't use code for counting or used incorrect logic.\n"
        "- Base Conversion: The model returned the input instead of converting.\n"
        "- Semantic (Christopher/Axel): The model provided a name instead of a relationship.\n"
        "- Dice Probability: The model failed to simulate or calculate the combinations.\n"
        "- Word Reversal/Spelling: The model failed simple string manipulation.\n"
        "- Sisters/Brothers: Logic error in counting family members.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Strengthen the distinction between 'Code' tasks and 'Direct Answer' tasks.\n"
        "2. Ensure the Python prompt explicitly asks for robust logic (itertools, loops, etc.).\n"
        "3. Improve the fallback mechanism to be extremely concise.\n"
        "4. Add more specific instructions in the Python prompt for common error types (base conversion, ciphers).\n"
        "5. Improve string cleaning of the final answer.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
