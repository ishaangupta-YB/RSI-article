
"""Version 4. Robust reasoning and Python-first approach."""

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
    Solve tasks by prioritizing Python for logic/math/strings and 
    using a structured CoT for relationship/logic reasoning.
    """
    
    # Strategy 1: Python-First
    # We use Python for almost everything because the small model is bad at mental math/spelling.
    # We instruct it to be very careful with formatting (comma-separated, etc).
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer on the last line. "
        "GUIDELINES:\n"
        "- If the task asks for a list, print elements joined by ', ' (e.g., print(', '.join(my_list))).\n"
        "- If the task is math, calculate it precisely.\n"
        "- If the task is a cipher or string manipulation, use Python string methods.\n"
        "- Do not print any explanation, just the answer."
    )

    for attempt in range(3):
        code_reply = env.small(python_prompt, temperature=0.0)
        code = extract(code_reply)
        
        # If the small model just gave a direct answer instead of code
        if not any(kw in code for kw in ["def ", "import ", "print", "=", "+", "-", "/", "*", "[", "'", '"']):
             # Check if it's a simple direct answer
             ans = code.strip().split('\n')[-1].replace("Final Answer:", "").strip()
             # Basic check: if it looks like a single word/number, return it
             return ans

        result = env.python(code)
        
        if result["stderr"]:
            python_prompt = (
                f"The previous Python code failed with error: {result['stderr']}\n"
                f"Original Task: {task}\n"
                "Please fix the code and provide the full corrected script."
            )
            continue
        
        stdout = result["stdout"].strip()
        if stdout:
            # Clean common artifacts
            ans = stdout.split('\n')[-1].strip()
            # Remove quotes if the model printed a string representation like "'result'"
            if (ans.startswith("'") and ans.endswith("'")) or (ans.startswith('"') and ans.endswith('"')):
                ans = ans[1:-1]
            return ans

    # Strategy 2: Structured Chain of Thought (for complex logic/relationships)
    # If Python fails, we use a more rigorous CoT prompt.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. Carefully trace relationships or logic.\n"
        "1. Break down the facts.\n"
        "2. Trace the connections.\n"
        "3. Determine the final answer.\n"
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
        "The agent uses a small model (env.small) to solve tasks.\n\n"
        "ANALYSIS OF PREVIOUS FAILURES:\n"
        "- Relationship logic: 'What is Zoe to Owen?' -> Got 'Zoe' instead of 'wife'. The model needs to reason about roles, not just names.\n"
        "- List formatting: 'Reverse this list' -> Got elements in wrong order or wrong format. Python's '.reverse()' or '[::-1]' is better.\n"
        "- Math/Base conversion: '1331 base 5 to base 10' -> Got '20311' (incorrect calculation). The model must use Python's `int(x, base)` or explicit math.\n"
        "- Social logic: 'How many female friends does James have?' -> Miscounted the set of people. Python logic or very careful CoT is needed.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Refine the Python prompt to emphasize list formatting (e.g., ', '.join(list)) and strict adherence to the task's requested output format.\n"
        "2. For math/base conversion, explicitly suggest using Python's built-in functions like `int(val, base)`.\n"
        "3. For logic/relationship tasks, the CoT fallback must be more rigorous about 'tracing' entities.\n"
        "4. Ensure the 'extract' and 'solve' functions handle string cleanup (like removing quotes) extremely well.\n"
        "5. If the small model outputs a list like ['a', 'b'], the code should try to interpret that or the prompt should prevent it.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    improved_source = env.big(prompt)
    return extract(improved_source)
