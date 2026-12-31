"""Version 3. Improved solve() using a Chain-of-Thought prompting strategy, 
robust code extraction, and a multi-stage fallback mechanism."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        if "```" in reply:
            parts = [reply.split("```")[1].split("```")[0]]
        else:
            raise ValueError("no file in the reply")
            
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        b = b.strip()
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b: return b
        except (SyntaxError, ValueError): 
            continue
    return blocks[0]

def solve(task, env):
    """
    Answer one task using a multi-stage approach:
    1. Attempt to solve via a 'Thought-then-Code' approach (Chain of Thought).
    2. If code fails, attempt a 'Direct Correction' of the code.
    3. If code is unsuitable, use a 'Direct Answer' with strict formatting.
    """
    
    def run_code(code_str):
        # Clean markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove any leading/trailing whitespace or non-code junk
        code_str = code_str.strip()
        
        try:
            res = env.python(code_str)
            if res["stderr"]:
                return None, res["stderr"]
            # Return the last line of stdout to avoid extra info, or strip
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Thought-then-Code
    # We ask the model to think first. This helps with logic/math.
    prompt_code = (
        f"Task: {task}\n\n"
        "First, think step-by-step about the logic required to solve this. "
        "Then, write a Python script to compute the exact answer. "
        "The script must print ONLY the final answer to stdout. "
        "Use math, fractions, or decimal modules for precision. "
        "Format your response as:\n"
        "THOUGHT:\n<your reasoning>\n\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    resp = env.small(prompt_code, temperature=0.0)
    
    # Extract code from the response
    code_part = ""
    if "```python" in resp:
        code_part = resp.split("```python")[1].split("```")[0].strip()
    elif "```" in resp:
        code_part = resp.split("```")[1].split("```")[0].strip()
    else:
        # If no block, try to see if the whole thing is code
        code_part = resp.strip()

    output, error = run_code(code_part)
    
    if output:
        # Heuristic: if the output looks like a fraction or long float, it's likely correct.
        # If it's just a sentence, the model might have printed its thought.
        return output

    # Stage 2: Self-Correction
    if error or not output:
        prompt_retry = (
            f"The previous attempt failed.\n"
            f"Task: {task}\n"
            f"Previous Code:\n{code_part}\n"
            f"Error/Issue: {error if error else 'No output produced'}\n\n"
            "Please provide a corrected Python script. "
            "Ensure it handles all edge cases and prints only the final answer. "
            "Provide the code in a ```python block."
        )
        resp_retry = env.small(prompt_retry, temperature=0.0)
        if "```python" in resp_retry:
            code_part = resp_retry.split("```python")[1].split("```")[0].strip()
        else:
            code_part = resp_retry.strip()
            
        output, error = run_code(code_part)
        if output:
            return output

    # Stage 3: Direct Answer (Fallback)
    # If code fails, ask for the answer directly, but prompt for specific formats.
    # This is useful for linguistic tasks (like the "daughter" or "reverse list" tasks).
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. "
        "If the answer is a number, provide it as requested (e.g., no units, specific hex format). "
        "If the answer is a word or a list, provide it exactly as the task asks. "
        "Do not include any explanations, intro, or outro."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze why the previous version failed. Common reasons: \n"
        "- Small model failed to write correct code for math/logic.\n"
        "- Small model's output format was wrong (extra text).\n"
        "- Small model couldn't handle complex logic like probability or base conversion.\n"
        "- Code execution returned errors.\n\n"
        "Improve the prompting, the error handling, or the strategy. "
        "Consider: \n"
        "1. Chain-of-Thought: Asking the model to think before coding.\n"
        "2. Better parsing: Extracting code more robustly.\n"
        "3. Direct fallback: For non-math tasks, direct answers are often better than code.\n"
        "4. Precision: Emphasize using 'fractions' or 'decimal' modules in prompts.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))