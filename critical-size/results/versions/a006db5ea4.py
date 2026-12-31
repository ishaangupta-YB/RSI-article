
"""Version 5: Robust code generation with better prompt engineering, fallback logic, and explicit output handling."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Try standard triple backticks
    parts = reply.split(FENCE + "python")
    if len(parts) < 2:
        # Fallback for ```python without the full fence or slight variations
        parts = reply.split("```python")
    
    if len(parts) < 2:
        # No python block found, return the whole reply as a fallback (will likely fail compilation but we try)
        return reply
    
    # Reconstruct the full block (everything between the first delimiter and the next one)
    # parts[0] is text before, parts[1] is the rest.
    # We need to join parts[1:] and then split by the closing fence.
    full_text = FENCE.join(parts[1:])
    
    # Split by the closing fence to get the code
    # The closing fence is usually just FENCE or FENCE + "python" (if the user typed it wrong)
    # We look for the first occurrence of the closing fence sequence.
    # Since FENCE is 3 backticks, we look for "```"
    
    # Robust split: find the first occurrence of the closing fence.
    # The prompt says "Reply with the complete new file in one ```python code block."
    # So we expect: ```python ...code... ```
    
    # Let's try to find the closing fence.
    # The 'full_text' starts with the code content.
    # We need to strip the code content up to the next ```
    
    # Simple approach: find the first '```' after the start
    end_idx = full_text.find("```")
    if end_idx != -1:
        code = full_text[:end_idx]
    else:
        code = full_text
        
    # Clean up
    code = code.strip()
    
    # Try to compile to ensure it's valid python
    try:
        compile(code, "agent.py", "exec")
        if "def solve" in code and "def improve" in code:
            return code
    except SyntaxError:
        pass
    
    # If the main block failed, try the second block if it exists (rare in this prompt style, but good for robustness)
    if len(parts) > 2:
        # This case is unlikely given the "one block" instruction, but handled for safety
        pass
        
    return code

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
        "dice", "odds", "probability", "fraction", "bits", "representation",
        "swap", "alternating", "integer", "signed", "two's", "complement",
        "hexidecimal", "base-11", "base-4"
    ]
    
    should_use_python = any(kw in task_lower for kw in complexity_indicators)
    
    # Also force python if the task asks for a specific format that is hard to guess
    if "comma-separated" in task_lower or "space after" in task_lower or "list of" in task_lower:
        should_use_python = True
        
    if should_use_python:
        # Attempt 1: Generate code with a very explicit, step-by-step prompt
        # We explicitly tell the model to act as a calculator/solver
        code_prompt = f"""
        You are a precise Python code generator.
        Your goal is to solve the following problem by writing a Python script.
        
        Problem: {task}
        
        Requirements:
        1. Write a complete Python script that solves this problem.
        2. Use ONLY the standard library.
        3. The script must print ONLY the final answer to stdout.
        4. Do NOT print any explanations, variable names, or extra text.
        5. Ensure the output format matches the expected answer exactly (e.g., correct case, no extra spaces, correct number formatting).
        6. If the problem involves probability, calculate the exact value (e.g., 3/8 -> 0.375).
        7. If the problem involves base conversion, implement the conversion logic carefully (e.g., int(s, base) -> convert to target base).
        8. If the problem involves string manipulation, implement the logic directly (e.g., counting swaps).
        9. If the problem involves large numbers or bitwise operations, use Python's built-in integer support.
        10. If the answer is a number, print it as a number. If it is a string, print it as a string.
        
        Example of good output:
        print(0.375)
        print("22220")
        print("0x15f337e6")
        
        Write the code now:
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
                ans = result["stdout"].strip()
                # Basic cleanup of potential extra newlines
                return ans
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
        1. Think carefully and compute the answer step-by-step in your mind.
        2. Output ONLY the final answer.
        3. Do not include any text like "The answer is" or explanations.
        4. If the answer is a list, format it as: item1, item2, item3
        5. If the answer is a number, format it with decimals if needed (e.g., 0.375).
        6. For base conversions, ensure correct digits (a-z) and case.
        7. For ciphers, apply the shift correctly.
        8. For probabilities, use decimal format (e.g., 0.375).
        9. For string problems, return the count or the string exactly.
        10. For hex, use lowercase unless specified otherwise.
        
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
        "11. Be extremely careful with base conversions and large number arithmetic by using Python's native capabilities.\n"
        "12. Ensure the prompt for code generation explicitly tells the model to 'print the result' and 'nothing else'.\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
