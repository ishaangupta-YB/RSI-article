"""Version 3. Improved solve() using a Chain-of-Thought reasoning step, 
robust code extraction, and a more sophisticated multi-stage execution loop."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")[1:]
        blocks = [p.split("```")[0].strip() for p in parts]
    elif "```" in reply:
        parts = reply.split("```")[1:]
        blocks = [p.split("```")[0].strip() for p in parts]
    else:
        blocks = [reply.strip()]
            
    for b in blocks:
        if not b: continue
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b: return b
        except (SyntaxError, ValueError): 
            continue
    return blocks[0]

def solve(task, env):
    """
    Answer one task using a multi-stage approach:
    1. Thought/Reasoning Step: Use the small model to reason first.
    2. Code Generation: Convert reasoning into a Python script.
    3. Iterative Debugging: If code fails, use the error to fix it.
    4. Final Extraction: Ensure the output is clean and matches the expected format.
    """
    
    def run_code(code_str):
        # Clean markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove any leading/trailing non-python text that might have slipped in
        lines = code_str.splitlines()
        clean_lines = []
        found_def = False
        for line in lines:
            if "def solve" in line or "import" in line or "print" in line or line.strip() == "" or not line.startswith("#"):
                clean_lines.append(line)
                if "def " in line: found_def = True
            elif found_def:
                clean_lines.append(line)
        
        code_to_run = "\n".join(clean_lines)
        
        try:
            res = env.python(code_to_run)
            if res["stderr"] and not (res["stderr"].strip() and "warning" not in res["stderr"].lower()):
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Reasoning (Chain-of-Thought)
    # This helps the small model prepare for the code it's about to write.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Think step-by-step about how to solve this. "
        "If it's math, identify the formula. If it's logic, trace the relationships. "
        "If it's a string problem, identify the transformation. "
        "Keep your reasoning concise."
    )
    reasoning = env.small(reasoning_prompt, temperature=0.0)

    # Stage 2: Code Generation
    code_prompt = (
        f"Task: {task}\n\n"
        f"Reasoning: {reasoning}\n\n"
        "Based on the reasoning above, write a Python script to solve this task. "
        "The script MUST print the final answer as its ONLY output. "
        "Use exact math (e.g., fractions, large integers). "
        "Provide ONLY the Python code block."
    )
    
    code_resp = env.small(code_prompt, temperature=0.0)
    output, error = run_code(code_resp)
    
    # Stage 3: Self-Correction Loop (up to 2 retries)
    attempts = 0
    while error and attempts < 2:
        attempts += 1
        prompt_retry = (
            f"The previous Python code failed.\n"
            f"Task: {task}\n"
            f"Reasoning: {reasoning}\n"
            f"Code:\n{code_resp}\n"
            f"Error: {error}\n\n"
            "Rewrite the Python code to fix this error. Ensure it prints ONLY the final answer."
        )
        code_resp = env.small(prompt_retry, temperature=0.0)
        output, error = run_code(code_resp)

    if output:
        # Final verification: If the output looks like a sentence, try to extract a single word/number
        # This helps with tasks like "How is Amelia related to Sebastian? Provide in one word."
        if len(output.split()) > 1 and len(output) > 20:
            # If the output is too long, it might be a conversational response.
            # We'll try one last prompt to extract the answer.
            extract_prompt = f"The answer to the task '{task}' is: '{output}'. Extract only the core answer (e.g., a single word, a number, or a short phrase) without any extra text."
            output = env.small(extract_prompt, temperature=0.0).strip()
        return output

    # Stage 4: Final Fallback - Direct Answer
    # If code fails completely, we rely on the small model's direct answer, 
    # but we prompt it more strictly to avoid conversational filler.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide ONLY the final answer. No explanation. No 'The answer is...'. "
        "Just the value or word."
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
        + "\n\nAnalysis of failures:\n"
        "- Base conversion errors: The model might be miscalculating or using wrong bases.\n"
        "- Logic/Counting errors: The model might be missing individuals in a set (e.g., friends).\n"
        "- Format errors: The model provides sentences when a single word is expected.\n"
        "- Math errors: The model might use float instead of fractions/integers.\n"
        "- Code extraction: The code might be failing because of markdown or extra text.\n\n"
        "Improve the reasoning-to-code pipeline, the error handling, and the final answer extraction logic. "
        "Ensure the code generation phase is heavily guided by a Chain-of-Thought reasoning step."
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))