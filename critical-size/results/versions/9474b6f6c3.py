
import re
import sys

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try to find a python code block."""
    # First, try to find a standard markdown block
    match = re.search(r'```python\s*\n(.*?)\n```', reply, re.DOTALL)
    if match:
        code = match.group(1)
        try:
            compile(code, "agent.py", "exec")
            if "def solve" in code and "def improve" in code:
                return code
        except:
            pass

    # Fallback: try to find any python block or just code
    # Look for any triple backtick block
    blocks = re.findall(r'```(?:python)?\s*\n(.*?)\n```', reply, re.DOTALL)
    for block in blocks:
        try:
            compile(block, "agent.py", "exec")
            if "def solve" in block and "def improve" in block:
                return block
        except:
            continue
            
    # Last resort: try to find "def solve" and "def improve" anywhere in the text
    # and extract the surrounding lines
    if "def solve" in reply and "def improve" in reply:
        # Find start of solve
        start = reply.find("def solve")
        # Find end of improve
        end = reply.find("def improve") + len("def improve")
        # This is risky if the structure is weird, but better than nothing
        # Let's try to grab the whole text if it contains both defs
        try:
            compile(reply, "agent.py", "exec")
            return reply
        except:
            pass
            
    raise ValueError("No valid code block found")

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy:
    # 1. Ask the small model to write a self-contained script that solves the specific task.
    # 2. The script must print ONLY the final answer.
    # 3. The prompt must explicitly ask for the code to be in a ```python block.
    # 4. The prompt must warn against markdown in the *output* of the script.
    
    prompt = (
        "Write a complete Python script to solve the following problem. "
        "The script must be enclosed in a ```python code block. "
        "The script must print ONLY the final answer to stdout. "
        "Do not print any explanations, markdown, or code inside the script's output. "
        "If the answer is a number, print the number. If it is a fraction, print 'numerator/denominator'. "
        "If it is a string, print the string. "
        "Use only the standard library. "
        "The script must contain 'def solve' and 'def improve' functions as per the agent structure. "
        "The 'solve' function should just call the logic for this specific task and print the result. "
        "The 'improve' function can be a dummy or minimal implementation. "
        "Problem:\n" + task + "\n\nWrite the code now:"
    )
    
    # Call the small model
    reply = env.small(prompt, max_tokens=350)
    
    try:
        code = extract(reply)
        result = env.python(code, stdin="")
        
        if result["stdout"]:
            return result["stdout"].strip()
        
        if result["stderr"]:
            # If there's an error, we can't return the answer. 
            # We return the error string so improve() can see it.
            return result["stderr"].strip()
            
        return ""
        
    except Exception as e:
        return f"Extraction Error: {str(e)}"

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    
    # Identify failures
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n" for r in wrong)
    
    # Construct a prompt for the big model to rewrite the agent
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nANALYSIS AND INSTRUCTIONS:\n"
        "1. The small model is weak at generating complex logic but decent at simple scripts. "
        "   The prompt to the small model must be extremely simple and direct. "
        "2. The extraction logic in `extract()` must be robust. It should look for ```python ... ``` blocks. "
        "3. The prompt to the small model must explicitly ask for the code to be in a markdown block. "
        "4. The prompt must instruct the model to print ONLY the answer, nothing else. "
        "5. The generated code must be a valid full script containing `def solve` and `def improve`. "
        "6. The `solve` function in the generated code should be self-contained for the specific task. "
        "7. If the small model fails to generate code, the agent should try to simplify the prompt or the task decomposition. "
        "8. Ensure the `extract` function handles cases where the model might miss the markdown fences or use different formats. "
        "9. The `improve` function should analyze the errors and provide specific instructions to the next generation. "
        "\n\nINSTRUCTIONS FOR REWRITE:\n"
        "1. Update `solve()` to use a prompt that explicitly asks for a Python script enclosed in markdown code blocks. "
        "2. The prompt must instruct the model to print ONLY the final answer, with no extra text. "
        "3. Update `extract()` to be more robust: look for ```python ... ``` blocks, strip them, and try to compile. "
        "4. Ensure the extracted code is a valid full script with `def solve` and `def improve`. "
        "5. If the small model fails to generate code, `solve()` should return a clear error message. "
        "6. Update `improve()` to analyze the failures and guide the next generation. "
        "7. The code generated by the small model must be syntactically correct and run without errors. "
        "\n\nReply with the complete new file in one ```python code block."
    )
    
    reply = env.big(prompt)
    return extract(reply)
