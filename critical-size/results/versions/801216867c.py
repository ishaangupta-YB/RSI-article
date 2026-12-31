
"""Version 2. Improved solve() with robust code extraction, multi-stage reasoning, and fallback mechanisms for complex logic/math."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for cases where markdown is malformed or missing
        if "def solve" in reply:
            return reply
        raise ValueError("no file in the reply")
    
    # Try to find the most complete block containing both functions
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: 
                return b
        except: 
            continue
    return blocks[0]


def solve(task, env):
    """
    Answer one task using a multi-step reasoning process.
    1. Attempts to generate a Python script to solve the task.
    2. If the script fails, it attempts to generate a 'thought' process + script.
    3. If all code attempts fail, it falls back to a direct answer.
    """

    def run_code(code_str):
        """Helper to clean and run code."""
        # Remove markdown if present
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0]
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0]
        
        code_str = code_str.strip()
        res = env.python(code_str)
        return res

    # Strategy 1: Direct Python Script
    # We ask for a script that prints the answer.
    prompt_script = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script should perform all calculations, base conversions, or logic required. "
        "At the very end, print ONLY the final answer string as requested by the task. "
        "Do not include any units, explanations, or extra text in the print output. "
        "Use standard library only."
    )
    
    script_reply = env.small(prompt_script, temperature=0.0)
    result = run_code(script_reply)
    
    if result["stdout"] and not result["stderr"]:
        return result["stdout"].strip()

    # Strategy 2: Reasoning + Code (Chain of Thought)
    # If the first attempt failed (likely due to logic errors in the script), 
    # we ask the model to think step-by-step and then provide the code.
    prompt_cot = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step. First, explain your reasoning. "
        "Then, write a Python script that implements this reasoning and prints the final answer. "
        "The final output of the script must be exactly the answer requested by the task. "
        "Wrap your Python code in a ```python block."
    )
    
    cot_reply = env.small(prompt_cot, temperature=0.0)
    result = run_code(cot_reply)
    
    if result["stdout"] and not result["stderr"]:
        return result["stdout"].strip()

    # Strategy 3: Direct Answer Fallback
    # If coding fails entirely, ask for the answer directly.
    # We provide the task and a strict instruction.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer as requested. Do not include any explanation, "
        "units, or extra text. Just the answer."
    )
    
    direct_answer = env.small(fallback_prompt, temperature=0.0).strip()
    # Clean up common artifacts like quotes or periods if the model added them
    if direct_answer.startswith('"') and direct_answer.endswith('"'):
        direct_answer = direct_answer[1:-1]
    if direct_answer.endswith('.') and len(direct_answer) > 1:
        # Only strip if it's likely a sentence-ending period, not part of a decimal
        if not direct_answer[-2].isdigit():
            direct_answer = direct_answer[:-1]
            
    return direct_answer


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI agent developer. Your goal is to improve the `solve()` function to increase the score.\n"
        "The current version has a score of " + str(report["score"]) + ".\n\n"
        "ANALYSIS OF FAILURES:\n" + cases + "\n\n"
        "COMMON FAILURE MODES IDENTIFIED:\n"
        "1. Math/Logic errors: The model might write code that is logically incorrect.\n"
        "2. Extraction errors: The script might print extra text or the extraction might fail.\n"
        "3. Formatting errors: Tasks requiring specific formats (hex, fractions, comma-separated) are failing.\n"
        "4. Complexity: Probability and complex word problems require step-by-step verification.\n\n"
        "IMPROVEMENT STRATEGIES:\n"
        "- Implement a multi-stage approach: try a direct script, then try a 'Chain of Thought' script.\n"
        "- Improve the `run_code` helper to be more resilient to markdown formatting.\n"
        "- Ensure the `solve` function handles different return types by being strict about the task's request.\n"
        "- Use `env.small` with temperature 0.0 for deterministic code generation.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Return the complete new file in one ```python code block."
    )
    return extract(env.big(prompt))
