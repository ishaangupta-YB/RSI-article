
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
    Improved solve() using a multi-stage Python-first strategy.
    It treats almost all tasks as coding tasks to leverage Python's precision.
    """
    
    # Stage 1: Python-Centric approach
    # We give the model a very strict instruction set to act as a code generator.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "Rules:\n"
        "1. The script must calculate the answer and print ONLY the final answer on the last line.\n"
        "2. For linguistic tasks (reversing, ciphers, etc.), use Python string methods.\n"
        "3. For lists, print elements joined by ', ' (e.g., 'item1, item2').\n"
        "4. For math, ensure you handle large numbers or hex if required.\n"
        "5. Do not print any explanations, reasoning, or extra text. Only the answer.\n"
        "6. If the answer is a string, do not print it with quotes (e.g., print(ans) not print(f'\"{ans}\"')).\n"
        "Example task: 'Reverse you, a, to'. Python: 'words = \"you, a, to\".split(\", \"); print(\", \".join(reversed(words)))'\n"
    )

    for attempt in range(3):
        code_reply = env.small(python_prompt, temperature=0.0)
        code = extract(code_reply)
        
        # Heuristic: If it's not code, see if it's just a direct answer
        if not any(kw in code for kw in ["def ", "import ", "print", "=", "+", "-", "/", "*", "[", "'", '"', "range", "len"]):
             return code.strip().split('\n')[-1].replace("Final Answer:", "").strip()

        result = env.python(code)
        
        if result["stderr"]:
            python_prompt = (
                f"The previous Python code failed with error: {result['stderr']}\n"
                f"Original Task: {task}\n"
                "Please fix the code and provide the full corrected script. Ensure it prints ONLY the answer."
            )
            continue
        
        stdout = result["stdout"].strip()
        if stdout:
            # Clean up common output issues
            # Take the last non-empty line
            lines = [l.strip() for l in stdout.split('\n') if l.strip()]
            if not lines: continue
            ans = lines[-1]
            
            # Remove quotes if the model printed a string representation like "'result'"
            if (ans.startswith("'") and ans.endswith("'")) or (ans.startswith('"') and ans.endswith('"')):
                ans = ans[1:-1]
            
            # If the model outputted a list-like string like "['a', 'b']", convert to "a, b"
            if ans.startswith('[') and ans.endswith(']'):
                try:
                    import ast
                    items = ast.literal_eval(ans)
                    if isinstance(items, list):
                        ans = ", ".join(map(str, items))
                except:
                    pass
                    
            return ans

    # Stage 2: Fallback to Chain of Thought (CoT)
    # Only used if Python fails 3 times.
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
        "- Logic/Reasoning: 'Linda's brother' task failed. The model didn't model the family tree correctly.\n"
        "- Formatting: 'Reverse list' task failed because the model included the prompt text in the output.\n"
        "- Complex Logic: 'Binary string swaps' failed because the model tried to reason textually instead of writing a simulation/algorithm in Python.\n"
        "- Math/Hex: The hex multiplication task failed (likely empty output or formatting error).\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Refine the Python prompt to be even more explicit about string formatting (comma-separated lists) and math.\n"
        "2. Add logic to the `solve` function to handle common 'garbage' in stdout (like 'The answer is: 5' -> '5').\n"
        "3. Improve the `extract` function to be more resilient.\n"
        "4. Ensure that if the small model returns a list-like string (e.g. ['a', 'b']), we convert it to the expected 'a, b' format.\n"
        "5. For math, encourage the model to use hex literals and handle signedness explicitly in the prompt.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    improved_source = env.big(prompt)
    return extract(improved_source)
