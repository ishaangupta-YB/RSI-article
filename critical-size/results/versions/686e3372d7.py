
"""Version 2. Improved solve() with multi-step reasoning, robust code extraction, and fallback strategies."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback for cases where the fence might be slightly different or missing
        if "```python" in reply:
            parts = [reply.split("```python")[1].split("```")[0]]
        else:
            raise ValueError("no file in the reply")
            
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]

def solve(task, env):
    """Answer one task using a multi-step approach: Reasoning, Code Execution, and Fallback."""

    def get_code(prompt):
        """Helper to get code from small model and clean it."""
        resp = env.small(prompt, temperature=0.0)
        # Try to find code block
        match = re.search(r"```(?:python)?\s*(.*?)\s*```", resp, re.DOTALL)
        if match:
            return match.group(1).strip()
        # If no block, try to see if the whole response looks like code
        if "import " in resp or "print(" in resp or "=" in resp:
            return resp.strip()
        return None

    # 1. Strategy: Chain of Thought + Python Code
    # We ask the small model to think step-by-step and then write code.
    # This helps with logic, math, and complex string manipulation.
    thought_prompt = (
        f"Task: {task}\n\n"
        "Step 1: Analyze the task and break it down into logical steps.\n"
        "Step 2: Write a Python script to perform these steps. "
        "The script must print the final answer as its only output.\n"
        "Use the standard library only.\n"
        "Provide your response in this format:\n"
        "REASONING: <your thought process>\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    resp = env.small(thought_prompt, temperature=0.0)
    
    # Attempt to extract code from the response
    code = None
    code_match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
    if code_match:
        code = code_match.group(1).strip()
    elif "CODE:" in resp:
        code = resp.split("CODE:")[1].strip()
        if code.startswith("```python"):
            code = code[9:].rsplit("```", 1)[0].strip()
        elif code.startswith("```"):
            code = code[3:].rsplit("```", 1)[0].strip()

    if code:
        # Try running the code
        result = env.python(code)
        if result["stderr"]:
            # Attempt 2: Fix the code
            fix_prompt = (
                f"The following Python code failed to solve the task: {task}\n"
                f"Code:\n{code}\n"
                f"Error: {result['stderr']}\n"
                "Provide ONLY the corrected Python code in a ```python block."
            )
            code = get_code(fix_prompt)
            if code:
                result = env.python(code)
        
        if result["stdout"]:
            # Clean output: take first line, strip whitespace/quotes
            out = result["stdout"].strip().split('\n')[0]
            # Remove quotes if the model printed a quoted string
            if (out.startswith('"') and out.endswith('"')) or (out.startswith("'") and out.endswith("'")):
                out = out[1:-1]
            return out

    # 2. Strategy: If code failed, try direct reasoning/answering
    # Some tasks (like Caesar ciphers or simple word reversals) are better handled by direct text.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. Do not include any explanation, "
        "introductory text, or labels. Just the answer itself."
    )
    
    # We use a second call to the small model to try a "direct answer" approach
    # if the code approach didn't yield a clean stdout.
    direct_resp = env.small(fallback_prompt, temperature=0.0)
    
    # Clean up common artifacts in direct answers
    ans = direct_resp.strip()
    # If the small model is being chatty, we might need to refine, 
    # but the prompt asks for "final answer only".
    
    return ans

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function. Current issues observed:\n"
        "1. Code extraction is fragile.\n"
        "2. The small model often provides prose instead of just the answer or code.\n"
        "3. Math/Logic errors: The small model needs a very clear path to Python code.\n"
        "4. Output cleaning: The returned answer might contain extra characters or be in the wrong format.\n"
        "5. Some tasks (like Caesar ciphers or simple string manipulation) might be easier with direct small-model answering if the code generation fails.\n\n"
        "Try to implement a more robust 'Reasoning -> Code -> Execute -> Verify' loop, and a clean fallback mechanism."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
