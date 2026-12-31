"""Version 3. Improved solve() with Chain-of-Thought, verification, and robust extraction."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        if "```" in reply:
            parts = [reply.split("```")[1].split("```")[0]]
        else:
            return reply # Fallback to whole text if no blocks found
            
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
    Advanced solving strategy:
    1. Use Chain-of-Thought to plan and reason.
    2. Generate Python code to execute the reasoning (math, logic, simulation).
    3. Use a verification loop to check if the code output makes sense.
    4. If code fails, attempt to debug.
    5. Final fallback to a direct answer if code is not viable.
    """

    def run_code(code_str):
        # Clean markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove potential leading/trailing junk
        code_str = code_str.strip()
        
        try:
            res = env.python(code_str)
            if res["stderr"] and not (len(res["stderr"]) < 5 and "warning" in res["stderr"].lower()):
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Reasoning + Code Generation
    # We ask the small model to think step-by-step first, then write code.
    # This helps with logic/math errors.
    prompt = (
        f"Task: {task}\n\n"
        "Instruction: Solve this task by writing a Python script. "
        "Follow these steps:\n"
        "1. Analyze the problem requirements.\n"
        "2. Write a Python script that calculates the answer precisely.\n"
        "3. The script MUST print ONLY the final answer to stdout.\n\n"
        "For math/probability: Use exact calculations (e.g., Fractions, loops, or combinatorics).\n"
        "For strings/lists: Use Pythonic manipulation.\n"
        "For logic/relationships: Model the entities as objects or dictionaries.\n"
        "Provide the code within a ```python block."
    )
    
    response = env.small(prompt, temperature=0.0)
    code_resp = extract(response)
    output, error = run_code(code_resp)

    # Stage 2: Debugging Loop (up to 2 retries)
    for _ in range(2):
        if output:
            # Basic verification: check if the output is empty or clearly garbage
            if len(output) > 0:
                return output
        
        # If we are here, code failed or output was empty
        prompt_retry = (
            f"The previous Python code failed or produced no output.\n"
            f"Task: {task}\n"
            f"Attempted Code:\n{code_resp}\n"
            f"Error/Issue: {error if error else 'No output'}\n\n"
            "Please rewrite the code. Ensure it handles all edge cases and prints the exact answer. "
            "Provide the code within a ```python block."
        )
        code_resp = extract(env.small(prompt_retry, temperature=0.0))
        output, error = run_code(code_resp)
        if output:
            return output

    # Stage 3: Direct Reasoning Fallback
    # If code is too hard, ask the model to reason and provide just the answer.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Solve the task. Think step by step, then provide ONLY the final answer. "
        "Do not include any explanations, preamble, or markdown in your final answer."
    )
    final_attempt = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Clean up common model conversational filler
    for filler in ["The answer is ", "Result: ", "Answer: "]:
        if final_attempt.startswith(filler):
            final_attempt = final_attempt[len(filler):].strip()
            
    return final_attempt

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent.\n"
        "The current agent uses a Python-based solver with a fallback mechanism.\n\n"
        "Current Score: " + str(report["score"]) + "\n"
        "Failures:\n" + cases + "\n\n"
        "Analysis of failures:\n"
        "- Some tasks require complex logic (family trees, graph theory, counting).\n"
        "- Some require precise math (probability, base conversion).\n"
        "- Some require strict formatting (comma-separated lists, hex values).\n"
        "- The small model occasionally hallucinates or fails to extract code correctly.\n\n"
        "Improvement Strategies:\n"
        "1. Refine the 'extract' logic to be more resilient.\n"
        "2. Improve the 'solve' prompt to encourage 'Chain of Thought' before coding.\n"
        "3. Enhance the 'run_code' function to handle more edge cases or clean output better.\n"
        "4. Add a more robust 'cleaning' step for the final output (removing 'The answer is...', etc.).\n"
        "5. If the task is clearly a text/logic task, perhaps use a different prompt than a code prompt.\n\n"
        "Return the complete improved source code in one ```python block.\n"
        "Rules: Keep solve(task, env) and improve(source, report, env) signatures."
    )
    
    # Use the big model to generate the improvement
    return extract(env.big(prompt))