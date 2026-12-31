
FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")
    if not parts: 
        parts = reply.split(FENCE + "py")
    if not parts: 
        parts = reply.split("```python")
    
    if not parts: 
        # If no fence found, try to find any code block or just return the whole text if it looks like code
        # Try generic backticks
        parts = reply.split("```")
        if len(parts) > 1:
            # Check if the next line is python or just text
            # We will assume the first block is code if it looks like it
            pass
        else:
            # If no code block found at all, assume the whole text is the code? 
            # Or raise error. Let's try to parse the whole text.
            return reply 

    # If we split by fence, the first part is usually preamble.
    # If split by "```python", the second part is the code.
    
    # Robust extraction logic:
    # 1. Look for triple backticks.
    # 2. Extract the content between them.
    # 3. Filter for python code if possible.
    
    blocks = []
    # Find all triple backtick blocks
    import re
    # Match ```python ... ``` or ``` ... ```
    pattern = r"```(?:python)?\s*(.*?)```"
    matches = re.findall(pattern, reply, re.DOTALL)
    
    if matches:
        blocks = matches
    else:
        # Fallback: if no backticks, maybe the whole text is code?
        # Or maybe it's just raw text.
        # If we have parts from the split above, use the first meaningful part.
        if len(parts) > 1:
            blocks.append(parts[1])
        else:
            blocks.append(reply)

    if not blocks:
        raise ValueError("no file in the reply")

    # Try to find the one that contains both functions
    for b in blocks:
        if "def solve" in b and "def improve" in b:
            return b
            
    # If not found, try to compile them
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            # Check if it has solve
            if "def solve" in b:
                return b
        except:
            continue
            
    return blocks[0]

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy:
    # 1. The small model is weak at math and logic. It MUST write code to solve the problem.
    # 2. We need to be extremely explicit about the output format.
    # 3. We need to handle the "reverse list" task (which was "posted, for, is" -> "is, for, posted").
    #    The previous attempt got "post, for, is" which suggests it might have reversed the string or split incorrectly.
    #    The input "posted, for, is" is a comma-separated list.
    #    We need to split by comma, strip whitespace, reverse, then join.
    # 4. Counting "8" in "2889" -> 2. Previous got 1. Likely off-by-one or string matching error.
    # 5. Base conversion: 452 (base 15) to base 8.
    #    4*15^2 + 5*15 + 2 = 900 + 75 + 2 = 977.
    #    977 in base 8: 977 / 8 = 122 rem 1; 122/8=15 rem 2; 15/8=1 rem 7; 1/8=0 rem 1 -> 1721.
    #    Previous got 23. Maybe it treated it as base 10? 452 base 10 to base 8 is 704.
    #    Maybe it did 4+5+2=11?
    #    The model needs to be forced to write a correct conversion script.
    # 6. Binary swaps: 010110010110001 -> 3.
    
    # We will construct a prompt that forces the model to:
    # 1. Parse the input carefully.
    # 2. Write a complete script.
    # 3. Print the result in a specific format.
    # 4. Handle edge cases (like list reversal, counting, base conversion).
    
    prompt = (
        "You are a Python coding assistant. Your task is to solve the following problem by writing a Python script.\n"
        "The script must compute the answer and print ONLY the answer to stdout.\n"
        "Do not print any explanation, variable names, or debug info.\n"
        "Do not use any external libraries.\n"
        "You must handle the input exactly as described.\n\n"
        "Problem:\n" + task + "\n\n"
        "Write a Python script that solves this problem. "
        "Make sure to:\n"
        "1. Parse the input string correctly (split by commas if necessary, strip whitespace).\n"
        "2. Perform the required computation (reversing, counting, converting bases, etc.).\n"
        "3. Print the result in the exact format requested (e.g., comma-separated, number, etc.).\n"
        "4. If the answer is a list, print it as 'item1, item2, item3'.\n"
        "5. If the answer is a number, print the integer.\n"
        "6. If the answer is a string, print the string.\n"
        "7. Double check your logic before printing.\n"
        "8. Ensure the code is syntactically correct.\n"
        "Print ONLY the final answer, nothing else.\n"
        "Start your code block with ```python and end with ```."
    )
    
    try:
        # Attempt to get code
        reply = env.small(prompt)
        code = extract(reply)
        
        # Run the code
        result = env.python(code)
        
        # Check for errors in execution
        if result["stderr"]:
            # If there is an error, we can't use the code.
            # Try a fallback: ask for the answer directly, but clean it up.
            # However, the small model is bad at direct math.
            # Let's try to ask it to fix the code or solve it directly with a simpler prompt.
            fallback_prompt = (
                "Solve the following problem directly. Do not write code. "
                "Just give me the answer. "
                "Problem: " + task + "\n\nAnswer:"
            )
            ans = env.small(fallback_prompt)
            ans = ans.strip()
            # Clean up
            if ans.startswith(FENCE):
                ans = ans.split(FENCE)[1].split("\n")[0]
            # Remove trailing punctuation if it's a number? No, keep it.
            # Remove any markdown if present
            ans = ans.strip()
            return ans.strip()
        
        # If successful, return the stdout
        output = result["stdout"].strip()
        
        # Post-processing: Ensure no extra whitespace or newlines
        return output
        
    except Exception as e:
        # If extraction fails or any other error
        # Fallback to direct answer
        fallback_prompt = (
            "Solve the following problem directly. Do not write code. "
            "Just give me the answer. "
            "Problem: " + task + "\n\nAnswer:"
        )
        ans = env.small(fallback_prompt)
        ans = ans.strip()
        if ans.startswith(FENCE):
            ans = ans.split(FENCE)[1].split("\n")[0]
        return ans.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze the mistakes:\n"
        "- The model often fails at parsing lists (e.g., 'posted, for, is' -> 'post, for, is' instead of 'is, for, posted').\n"
        "- The model often fails at counting (e.g., '8' in '2889' -> 1 instead of 2).\n"
        "- The model often fails at base conversion.\n"
        "- The model often fails at logic (e.g., binary swaps).\n"
        "\n"
        "Improve the solve() function to:\n"
        "1. Be extremely explicit in the prompt about parsing the input string (split by comma, strip spaces).\n"
        "2. Force the model to write a script that handles these specific edge cases.\n"
        "3. If the code execution fails, try a simpler direct answer prompt, but be aware the model is weak at direct math.\n"
        "4. Ensure the code generation prompt is robust against the small model's weaknesses.\n"
        "5. Add a step to verify the output format matches the expected format (e.g., comma-separated list).\n"
        "\n"
        "Reply with the complete new file in one ```python code block."
    )
    return extract(env.big(prompt))
