"""Version 3. Improved solve() using a multi-step reasoning-then-code approach and better output cleaning."""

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
    Enhanced solving strategy:
    1. Thought/Reasoning step: Use small model to break down the problem.
    2. Code Generation: Write Python code based on the reasoning.
    3. Execution & Verification: Run code and check for common formatting issues.
    4. Fallback: Direct answer if code fails.
    """
    
    def clean_output(text):
        """Cleans potential extra text/newlines from model outputs."""
        if not text: return ""
        text = text.strip()
        # Remove common prefixes if the model was chatty
        prefixes = ["Answer: ", "Result: ", "The answer is ", "The final answer is "]
        for p in prefixes:
            if text.lower().startswith(p.lower()):
                text = text[len(p):].strip()
        return text

    def run_code(code_str):
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        try:
            res = env.python(code_str)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Step 1: Internal Reasoning (Chain of Thought)
    # We use the small model to "think" first. This helps with logic/math.
    thought_prompt = (
        f"Task: {task}\n\n"
        "Break down this problem step by step. Identify the math, logic, or transformations needed. "
        "Do not give the final answer yet, just the reasoning steps."
    )
    thought = env.small(thought_prompt, temperature=0.0)

    # Step 2: Code Generation based on reasoning
    code_prompt = (
        f"Task: {task}\n\n"
        f"Reasoning: {thought}\n\n"
        "Based on the reasoning above, write a Python script to solve this. "
        "The script MUST print the final answer as its ONLY output. "
        "Use 'import math', 'from fractions import Fraction', 'import sys' as needed. "
        "Ensure the output is exactly what is required (e.g., a fraction like '1/2', "
        "a hex value like '0x123', or a single word). "
        "Provide ONLY the Python code block."
    )
    
    code_resp = env.small(code_prompt, temperature=0.0)
    output, error = run_code(code_resp)
    
    if output:
        return clean_output(output)

    # Step 3: Self-Correction (If code failed)
    if error:
        retry_prompt = (
            f"Task: {task}\n"
            f"Reasoning: {thought}\n"
            f"Failed Code:\n{code_resp}\n"
            f"Error: {error}\n\n"
            "Fix the Python code. Ensure it handles the edge cases mentioned in the reasoning. "
            "Print ONLY the final answer. Provide ONLY the Python code."
        )
        code_resp = env.small(retry_prompt, temperature=0.0)
        output, error = run_code(code_resp)
        if output:
            return clean_output(output)

    # Step 4: Final Fallback - Direct Answer with specific formatting instruction
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. No explanation. No extra text. "
        "If the task asks for a fraction, use 'a/b'. If hex, use '0x...'. "
        "If a list, follow the requested format exactly."
    )
    return clean_output(env.small(fallback_prompt, temperature=0.0))


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The goal is to maximize the 'score' in the report.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalysis of failures:\n"
        "- Math errors (probabilities, base conversions, complex arithmetic).\n"
        "- Logic errors (family trees, string manipulations).\n"
        "- Formatting errors (returning '113823' instead of '0x1bc9f', or extra text).\n"
        "- Reasoning errors (missing steps in logic).\n\n"
        "Improve the solve() function. Consider: \n"
        "1. Implementing a 'Chain of Thought' step where the model reasons before coding.\n"
        "2. Improving the cleaning of the final output.\n"
        "3. Providing better instructions in the code-generation prompt (e.g., mentioning Fraction, hex, etc.).\n"
        "4. Handling different types of tasks (math vs. logic vs. string) more robustly.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))