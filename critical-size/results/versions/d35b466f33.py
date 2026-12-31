import re
import sys

# Increase token limit slightly for solve to allow better reasoning if needed, 
# though the constraint says 350. We stick to 350 but optimize the prompt.
FENCE = "`" * 3

def extract(reply):
    """
    Extract a valid Python script from the model's reply.
    Prioritizes robust extraction of code blocks containing `def solve` and `def improve`.
    """
    # 1. Try to find a standard markdown block with 'python' or just 'text'
    # Pattern: ``` followed by optional 'python', newline, code, newline, ```
    pattern = r'```(?:python)?\s*\n(.*?)\n```'
    matches = re.findall(pattern, reply, re.DOTALL)
    
    for block in matches:
        # Clean up the block (strip surrounding whitespace)
        code = block.strip()
        try:
            compile(code, "agent.py", "exec")
            # Check for required functions
            if "def solve" in code and "def improve" in code:
                return code
        except SyntaxError:
            continue

    # 2. Fallback: Try to find any block that looks like code, even without language tag
    # Sometimes models output ```python ... ``` but the regex might fail if there are extra newlines
    # Or they use ``` ... ``` without language
    # Let's try a broader regex that captures anything between backticks if the first failed
    # But first, let's try to find "def solve" and "def improve" in the whole text if no block worked
    # and try to extract the whole text as code (risky but last resort)
    
    if "def solve" in reply and "def improve" in reply:
        # Try to clean up the reply to remove markdown artifacts if they exist
        # Remove markdown headers or other text before/after
        # This is tricky. Let's try to just compile the whole reply if it looks like code
        try:
            compile(reply, "agent.py", "exec")
            return reply
        except:
            pass
            
    # 3. Last resort: Try to find the code between the first ``` and the last ```
    # This handles cases where the model puts text before/after
    start_idx = reply.find("```")
    if start_idx != -1:
        end_idx = reply.rfind("```")
        if end_idx > start_idx:
            # Extract the content between the first and last triple backtick
            # We need to be careful if there are multiple blocks, but usually it's one big one.
            # Let's assume the first block is the code.
            # Re-use the logic from step 1 but on the substring
            # Actually, let's just try to extract the content between the first ``` and the next ```
            # This handles the case where there is only one block.
            pass # Handled by step 1 mostly.
            
    # If we are here, we failed to find a clean block.
    # Try to find the block again with a more permissive regex (allowing spaces inside the fence)
    # e.g. ``` python (with space)
    permissive_pattern = r'```\s*(?:python)?\s*\n(.*?)\n\s*```'
    matches = re.findall(permissive_pattern, reply, re.DOTALL)
    for block in matches:
        code = block.strip()
        try:
            compile(code, "agent.py", "exec")
            if "def solve" in code and "def improve" in code:
                return code
        except:
            continue
            
    raise ValueError("No valid code block found containing both def solve and def improve")

def solve(task, env):
    """
    Answer one task. Return the answer as a string.
    Strategy:
    1. Construct a prompt that forces the model to write a self-contained script.
    2. The script must solve the specific task and print ONLY the answer.
    3. The script must contain `def solve` and `def improve` to satisfy the extraction logic.
    4. Use the small model (fast, weak) but with a very clear, constrained prompt.
    """
    
    # The prompt is designed to be extremely explicit about the output format to avoid 
    # the "Extraction Error" seen in previous attempts.
    prompt = (
        "You are a Python code generator. Write a complete Python script to solve the following problem.\n"
        "The script must:\n"
        "1. Contain `def solve()` and `def improve()` functions.\n"
        "2. `solve()` must solve the problem below and print ONLY the final answer as a string (no extra text).\n"
        "3. `improve()` can be a simple placeholder that returns None.\n"
        "4. The entire script must be inside a single ```python code block.\n\n"
        "Problem:\n" + task + "\n\n"
        "Code:\n"
    )
    
    # Call the small model
    # max_tokens=350 is the limit. We need to be concise.
    reply = env.small(prompt, max_tokens=350, temperature=0.0)
    
    try:
        code = extract(reply)
        result = env.python(code, stdin="")
        
        if result["stdout"]:
            return result["stdout"].strip()
        
        if result["stderr"]:
            # If there's a runtime error, return the error so improve() can fix it.
            # This is better than crashing.
            return result["stderr"].strip()
            
        return ""
        
    except Exception as e:
        return f"Extraction Error: {str(e)}"

def improve(source, report, env):
    """
    Write a better version of this file. Return its complete source code as a string.
    Uses the big model to analyze failures and generate a robust new version.
    """
    
    # Identify failures
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    if not wrong:
        # If no failures, just return the current source or a slight optimization
        return source
        
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n" for r in wrong)
    
    # Construct a prompt for the big model.
    # We emphasize robustness in extraction and prompt engineering.
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nINSTRUCTIONS FOR REWRITE:\n"
        "1. The `extract` function must be extremely robust. It should:\n"
        "   - Search for ```python ... ``` blocks.\n"
        "   - Handle variations like ``` ... ``` or ```python ... ``` with extra spaces.\n"
        "   - Verify the extracted code contains `def solve` and `def improve`.\n"
        "   - Try to compile the code to ensure it's valid before returning.\n"
        "   - If no valid block is found, raise a clear error.\n\n"
        "2. The `solve` function's prompt to the small model must be:\n"
        "   - Very explicit about the output format (ONLY the answer).\n"
        "   - Explicitly requesting the code to be in a markdown block.\n"
        "   - Providing the full problem statement clearly.\n"
        "   - Instructing the model to write a self-contained script with `def solve` and `def improve`.\n\n"
        "3. The small model is weak at mental math. The generated code should use Python's arithmetic capabilities.\n"
        "4. The small model might miss markdown. The `extract` function must handle this.\n"
        "5. Ensure the generated code is syntactically correct.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    reply = env.big(prompt)
    return extract(reply)