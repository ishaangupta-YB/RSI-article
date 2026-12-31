
"""Version 3. Improved solve() with a multi-stage classification and execution engine.
The agent now attempts to classify the task type to choose the best strategy:
1. Semantic/Short Answer: Direct small model reasoning.
2. Computational/Math/Logic: Python code generation with robust libraries.
3. String Manipulation: Specialized Python logic.

It also features a cleaner output parser to handle common formatting errors 
(like list brackets or extra text)."""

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

def clean_answer(ans):
    """Cleans common formatting issues from the model's output."""
    ans = ans.strip()
    # Remove common list formatting like ['a', 'b'] -> a, b
    if ans.startswith("[") and ans.endswith("]"):
        ans = ans[1:-1].replace("'", "").replace('"', "")
        # Convert ['a', 'b'] to a, b
        if "," in ans:
            ans = ", ".join([x.strip() for x in ans.split(",")])
    
    # Remove quotes
    ans = ans.strip("'\"")
    return ans

def solve(task, env):
    """Answer one task using a multi-strategy approach."""
    
    # Strategy 1: Detect if it's a semantic/linguistic task
    # We use a very fast small model call to decide if Python is likely to fail.
    classifier_prompt = (
        f"Task: {task}\n\n"
        "Is this task primarily a linguistic, semantic, or simple word task (like spelling, "
        "deciphering a short phrase, or answering a relationship question)? "
        "Answer only 'YES' or 'NO'."
    )
    is_semantic = env.small(classifier_prompt, temperature=0.0).strip().upper()
    
    if "YES" in is_semantic:
        # Direct reasoning approach
        reasoning_prompt = (
            f"Task: {task}\n\n"
            "Provide the final answer as a single word, a short phrase, or the requested format. "
            "Do not include any explanations, quotes, or extra text. "
            "If it's a list, follow the requested format exactly."
        )
        ans = env.small(reasoning_prompt, temperature=0.0)
        return clean_answer(ans)

    # Strategy 2: Computational/Math/Logic using Python
    # We use a more sophisticated prompt to encourage high-precision code.
    code_prompt = (
        f"Task: {task}\n\n"
        "Instructions:\n"
        "1. Write a Python script to solve this task precisely.\n"
        "2. Use 'itertools' for combinations/permutations if needed.\n"
        "3. For probability, use exact fractions or high-precision floats as requested.\n"
        "4. For base conversion, implement the logic manually or using int(x, base).\n"
        "5. The script MUST print ONLY the final answer as the last line.\n"
        "6. If the answer is a fraction, print it as 'numerator/denominator'.\n"
        "7. Ensure the output matches the expected format (e.g., no brackets, no 'result=').\n"
        "Return ONLY the python code inside a code block."
    )
    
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
                # Check for common 'garbage' outputs
                if ans.lower() not in ["error", "none", "nan", ""]:
                    # If it looks like a Python list representation, clean it
                    return clean_answer(ans)
        
        # Error feedback loop
        code_prompt = (
            f"The previous Python code failed or produced an incorrect result.\n"
            f"Task: {task}\n"
            f"Error/Output: {result['stderr'] if result['stderr'] else result['stdout']}\n"
            f"Please rewrite the Python script to fix this. Be extremely careful with logic and edge cases. "
            "Return ONLY the code block."
        )

    # Strategy 3: Final Fallback (Direct small model reasoning)
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No explanation."
    )
    fallback_ans = env.small(fallback_prompt, temperature=0.0)
    return clean_answer(fallback_ans)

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
        "1. Semantic tasks: The classifier might be too sensitive or the cleaning logic is insufficient.\n"
        "2. Math tasks: Probability and base conversion failed. Code needs to be more robust.\n"
        "3. Formatting: The agent returned ['a', 'b'] instead of 'a, b'.\n"
        "4. Logic: Some counting tasks were mathematically incorrect.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Refine the 'clean_answer' function to handle more edge cases (brackets, quotes, etc.).\n"
        "- Improve the 'solve' flow: Classifier -> Python -> Fallback.\n"
        "- In the Python prompt, emphasize using 'itertools' and exact math.\n"
        "- Ensure the Python code handles base conversion and probability correctly.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
