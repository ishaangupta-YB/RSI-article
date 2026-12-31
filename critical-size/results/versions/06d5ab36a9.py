
"""Version 4, improved for robust code generation, precise output handling, and fallback strategies."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback if the delimiter format is slightly different or missing
        parts = reply.split("```python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    
    # Reconstruct the full block
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]

def solve(task, env):
    """
    Answer one task. Return the answer as a string.
    
    Strategy:
    1. Analyze the task. If it involves math, logic, counting, string manipulation, or requires exact formatting,
       generate a Python script to solve it. This leverages the small model's ability to write code better than it can compute.
    2. Use env.small to generate the code.
    3. Run the code with env.python.
    4. If the code generation fails or execution fails, try a direct answer from the small model with strict formatting instructions.
    5. If all else fails, return a generic error string or the task itself (though we aim to avoid this).
    """
    
    task_lower = task.lower()
    
    # Heuristic: Identify tasks requiring precise computation or logic
    # Patterns that are hard for small LLMs to compute directly but easy to code
    complexity_indicators = [
        "count", "sum", "average", "probability", "permutation", "combination",
        "reverse", "sort", "list", "array", "string", "word", "spell",
        "legs", "animals", "math", "calculate", "formula", "equation",
        "logic", "deduce", "reason", "binary", "hex", "octal", "roman",
        "palindrome", "anagram", "frequency", "unique", "distinct",
        "sequence", "pattern", "next", "previous", "range", "factorial",
        "prime", "divisible", "modulo", "remainder", "greatest", "least",
        "minimum", "maximum", "median", "mode", "base", "cipher", "decrypt",
        "convert", "translate", "encrypt", "decode", "encode", "integer",
        "decimal", "letter", "character", "appearance", "occurrence",
        "dice", "odds", "probability", "fraction", "bits", "representation"
    ]
    
    should_use_python = any(kw in task_lower for kw in complexity_indicators)
    
    # Also force python if the task asks for a specific format that is hard to guess (e.g., "comma-separated")
    if "comma-separated" in task_lower or "space after" in task_lower or "list of" in task_lower:
        should_use_python = True
        
    if should_use_python:
        # Attempt 1: Generate code to solve the task with a very explicit prompt
        # We explicitly tell the model to act as a calculator/solver
        # We provide few-shot examples in the prompt implicitly by being very specific about the logic.
        code_prompt = f"""
        Write a Python script that solves the following problem.
        The script must print ONLY the final answer to stdout.
        Do not print any explanations, variable names, or extra text.
        The format must match the expected output exactly.
        
        Problem:
        {task}
        
        Instructions for the script:
        1. Parse the input problem statement carefully.
        2. Perform the necessary calculations or string manipulations using standard library only.
        3. Ensure the output is formatted exactly as requested (e.g., specific casing, no extra spaces, correct base representation).
        4. Print the result using print(result).
        5. If the problem involves probability with dice, simulate or calculate all combinations.
        6. If the problem involves string reversal or cipher, implement the logic directly.
        7. If the problem involves bit counting, use bin() and count().
        
        Example logic patterns:
        - Reverse string: s[::-1]
        - Caesar cipher: shift each char by -key (or +key depending on encryption)
        - Probability: count favorable / total combinations
        - Bit count: bin(n).count('1')
        """
        
        try:
            # Generate code
            code_response = env.small(code_prompt, max_tokens=300)
            code = code_response.strip()
            
            # Clean up markdown if present
            code = code.replace("```python", "").replace("```", "").strip()
            
            # Run the code
            result = env.python(code)
            
            if not result["stderr"] and result["stdout"]:
                return result["stdout"].strip()
            else:
                # Code execution failed or returned nothing
                pass
        except Exception:
            pass

        # Attempt 2: Simplified code generation with a focus on the specific task type
        # If the first attempt failed, try to be more generic but still precise about the task.
        simple_code_prompt = f"""
        Write a Python program that calculates the answer to: {task}.
        The program should only output the final answer as a string or number.
        No extra text.
        """
        try:
            code = env.small(simple_code_prompt, max_tokens=300)
            code = code.replace("```python", "").replace("```", "").strip()
            
            # Ensure it runs
            if "def solve" in code and "print" not in code:
                code += "\nif __name__ == '__main__':\n    solve()"
            
            result = env.python(code)
            if not result["stderr"] and result["stdout"]:
                return result["stdout"].strip()
        except Exception:
            pass

        # Attempt 3: Direct answer from small model with strict formatting
        # If code generation fails twice, we try to force the model to compute it directly.
        direct_prompt = f"""
        Task: {task}
        
        Instructions:
        1. Think carefully.
        2. Compute the answer.
        3. Output ONLY the final answer.
        4. Do not include any text like "The answer is" or explanations.
        5. If the answer is a list, format it as: item1, item2, item3
        6. If the answer is a number, format it with decimals if needed.
        7. For base conversions, ensure correct digits (a-z) and case.
        8. For ciphers, apply the shift correctly.
        9. For probabilities, use reduced fraction format (e.g. 331/816).
        10. For string reversal, reverse the string exactly.
        
        Final Answer:
        """
        return env.small(direct_prompt, max_tokens=350).strip()

    # Default: Use small for simple tasks that don't require code
    return env.small(task + "\n\nReply with only the final answer.", max_tokens=350).strip()


def improve(source, report, env):
    """
    Write a better version of this file.
    Uses the big model to analyze errors and rewrite the logic.
    """
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" 
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nInstructions for the new version:\n"
        "1. In solve(), analyze the task type. If it involves math, logic, string manipulation, counting, or specific formatting (like lists, bases, ciphers), use env.python to execute a generated script. This avoids hallucinations in the small model.\n"
        "2. Use env.small to generate the Python code for the specific task. Ensure the code prints ONLY the answer.\n"
        "3. If code generation fails or execution fails, try a second attempt with a simplified prompt.\n"
        "4. If both code attempts fail, try a direct answer from the small model with strict formatting instructions.\n"
        "5. Ensure the output format matches exactly (trimming, no extra text, correct casing, correct base representation).\n"
        "6. Handle edge cases in the generated code (e.g., empty lists, zero counts, specific base constraints).\n"
        "7. Keep the extract() function robust.\n"
        "8. Specifically handle probability calculations by generating code to iterate combinations or calculate factorials.\n"
        "9. Specifically handle string reversals and cipher decryption by generating code to perform the transformation.\n"
        "10. Keep the code generation prompts very explicit about the algorithm required (e.g., 'use bin().count()', 'shift characters by -3').\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
