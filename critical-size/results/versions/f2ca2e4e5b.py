
import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    patterns = [r"```python\s*(.*?)\s*```", r"```\s*(.*?)\s*```"]
    for pattern in patterns:
        matches = re.findall(pattern, reply, re.DOTALL)
        if matches:
            for block in matches:
                try:
                    compile(block, "agent.py", "exec")
                    if "def solve" in block: return block
                except: continue
            return matches[0]
    
    try:
        compile(reply, "agent.py", "exec")
        if "def solve" in reply: return reply
    except:
        pass
    return reply

def solve(task, env):
    """
    Solve tasks by aggressively using Python for everything, 
    including linguistic, logical, and mathematical reasoning.
    """
    
    # Strategy 1: The "Python-First" approach.
    # We treat the small model as a code generator.
    # We instruct it to handle logic, math, and string formatting within Python.
    
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must perform all logic and calculations. "
        "If the task asks for a specific format (like a comma-separated list), "
        "the script must print the result in that exact format using print(). "
        "Example: For 'reverse you, a, to', the script should print 'to, a, you'. "
        "Example: For math problems, calculate the exact value. "
        "The script must print ONLY the final answer on the last line. "
        "Do not print explanations, labels, or 'The answer is:'."
    )

    for attempt in range(3):
        code_reply = env.small(python_prompt, temperature=0.0)
        code = extract(code_reply)
        
        # If the small model failed to write code and just gave a direct answer
        if not any(kw in code for kw in ["def ", "import ", "print", "=", "+", "-", "/", "*", "[", "'", '"', "range", "for"]):
             # Check if it's a simple direct answer
             return code.strip().split('\n')[-1].replace("Final Answer:", "").strip()

        result = env.python(code)
        
        if result["stderr"]:
            python_prompt = (
                f"The previous Python code failed with error: {result['stderr']}\n"
                f"Original Task: {task}\n"
                "Please fix the code and provide the full corrected script. "
                "Ensure you handle potential errors like division by zero or index errors."
            )
            continue
        
        stdout = result["stdout"].strip()
        if stdout:
            # Clean up common artifacts from stdout
            lines = stdout.split('\n')
            ans = lines[-1].strip()
            # Remove quotes if the model printed a string representation like "'result'"
            if (ans.startswith("'") and ans.endswith("'")) or (ans.startswith('"') and ans.endswith('"')):
                ans = ans[1:-1]
            # Remove trailing periods if they aren't part of a hex/decimal number
            if ans.endswith('.') and not re.search(r'[0-9a-fA-F]$', ans[:-1]):
                ans = ans[:-1]
            return ans

    # Strategy 2: Fallback to Chain of Thought if Python fails or code generation is poor.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. Show your reasoning clearly. "
        "At the very end, provide the final answer on a new line starting with 'Final Answer: '"
    )
    cot_reply = env.small(cot_prompt, temperature=0.0)
    
    if "Final Answer:" in cot_reply:
        ans = cot_reply.split("Final Answer:")[-1].strip()
        if ans.endswith('.') and len(ans) > 1:
            ans = ans[:-1]
        return ans
    
    return cot_reply.strip().split('\n')[-1]


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent.\n"
        "The agent uses a small model (env.small) to solve tasks via Python code or CoT.\n\n"
        "ANALYSIS OF PREVIOUS FAILURES:\n"
        "- Logic/Word Problems: 'Linda has 1 brothers...' -> The model failed to model the relationships. It must use Python to represent entities and their relationships.\n"
        "- Formatting: 'Reverse this list...' -> The model included the task instruction in the output. The Python script must print ONLY the formatted result.\n"
        "- Algorithmic: 'Binary string swaps...' -> The model tried to reason in text. It must use a Python algorithm (like checking parity of 0s and 1s at even/odd positions).\n"
        "- Hex/Math: '((0x9f8c * 0xc641)...)' -> The model failed to handle signed hex or large integers. Python handles arbitrary precision integers naturally; the script should use them.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Strengthen the Python-centric instruction. The model should treat every task as a programming problem.\n"
        "2. Emphasize that 'stdout' must be the EXACT answer. No 'The answer is: ', no extra words.\n"
        "3. For linguistic tasks, explicitly tell the model to use Python string methods or list manipulations.\n"
        "4. For math, tell the model to perform the calculation in Python to avoid mental arithmetic errors.\n"
        "5. Improve the 'extract' and 'stdout' cleaning logic to handle edge cases like quotes or trailing periods.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    improved_source = env.big(prompt)
    return extract(improved_source)
