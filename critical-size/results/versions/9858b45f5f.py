
import re
import math

FENCE = "`" * 3

def extract(reply):
    """Find the code block in a reply."""
    patterns = [r"```python\s*(.*?)\s*```", r"```\s*(.*?)\s*```"]
    for pattern in patterns:
        matches = re.findall(pattern, reply, re.DOTALL)
        if matches:
            for block in matches:
                try:
                    compile(block, "agent.py", "exec")
                    return block
                except: continue
            return matches[0]
    try:
        compile(reply, "agent.py", "exec")
        return reply
    except:
        pass
    return reply

def solve(task, env):
    """
    Solve tasks by prioritizing Python execution for all logic, 
    including math, string manipulation, and counting.
    """
    
    # We use a very strict system prompt to force Python for everything.
    # The small model is unreliable at math/spelling but okay at writing code.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer on the last line. "
        "Rules:\n"
        "1. If the task asks for a list, print elements separated by ', ' (comma and space).\n"
        "2. If the task is math, calculate the exact value.\n"
        "3. If the task is bitwise/hex, use hex() and format appropriately.\n"
        "4. Do not include any text, explanations, or 'The answer is:' in stdout.\n"
        "5. Use 'import math' if needed.\n"
        "6. Ensure the final line is the raw answer."
    )

    last_error = ""
    
    for attempt in range(3):
        code_reply = env.small(python_prompt, temperature=0.0)
        code = extract(code_reply)
        
        # If the model just gave a direct answer instead of code
        if not any(kw in code for kw in ["def ", "import ", "print", "=", "+", "-", "/", "*", "[", "'", '"', "math"]):
             # Check if it's a simple direct answer
             ans = code.strip().split('\n')[-1].replace("Final Answer:", "").strip()
             # Quick validation: if it's just a single word or number, it's likely the answer
             if len(ans) < 100:
                return ans.strip("'\"")

        result = env.python(code)
        
        if result["stderr"]:
            last_error = result["stderr"]
            python_prompt = (
                f"The previous Python code failed with error: {last_error}\n"
                f"Original Task: {task}\n"
                "Please fix the code and provide the full corrected script. "
                "Ensure you print ONLY the final answer."
            )
            continue
        
        stdout = result["stdout"].strip()
        if stdout:
            # Clean up common artifacts: trailing newlines, quotes, or 'The answer is: '
            lines = stdout.split('\n')
            ans = lines[-1].strip()
            # Remove potential "The answer is: " prefix if the model ignored instructions
            ans = re.sub(r"^(?i)the answer is:\s*", "", ans)
            # Remove surrounding quotes
            if (ans.startswith("'") and ans.endswith("'")) or (ans.startswith('"') and ans.endswith('"')):
                ans = ans[1:-1]
            return ans

    # Final fallback: try to extract anything from the last small model call
    # if all Python attempts failed.
    fallback_reply = env.small(f"Solve this task and provide only the answer: {task}", temperature=0.0)
    ans = fallback_reply.strip().split('\n')[-1].replace("Final Answer:", "").strip()
    return ans.strip("'\"")


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent.\n"
        "The agent uses a small model (env.small) to solve tasks via Python code or CoT.\n\n"
        "ANALYSIS OF PREVIOUS FAILURES:\n"
        "1. Formatting Error: Task asked for comma-separated list, but model gave partial or wrong format.\n"
        "2. Math Error: Model provided a verbal answer instead of just the number, or calculated incorrectly.\n"
        "3. Logic Error: Counted incorrectly (e.g., animals/legs).\n"
        "4. Bitwise Error: Failed to handle hex/bitwise logic correctly.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. The Python approach is the most robust. The prompt must explicitly demand 'ONLY the final answer' and 'comma-separated' for lists.\n"
        "2. Improve the 'extract' function to be more aggressive in finding code.\n"
        "3. Improve the cleanup of 'stdout' to strip 'The answer is:' and quotes.\n"
        "4. Explicitly instruct the model to use the 'math' library and handle bitwise operations using Python's native operators.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    improved_source = env.big(prompt)
    return extract(improved_source)
