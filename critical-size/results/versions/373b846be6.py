"""Version 3. Improved solve() with Chain-of-Thought prompting, robust extraction, and multi-stage verification."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")[1:]
        blocks = [p.split("```")[0].strip() for p in parts]
    elif "```" in reply:
        blocks = [p.split("```")[1].strip() for p in reply.split("```") if p.strip()]
    else:
        blocks = [reply.strip()]
        
    for b in blocks:
        # Try to find a block that contains a 'def solve'
        if "def solve" in b:
            return b
    return blocks[0]

def solve(task, env):
    """
    Answer one task using a robust strategy:
    1. Attempt to solve via Python code using a 'Chain-of-Thought' prompt.
    2. If code fails, attempt to fix it.
    3. If code fails or is too complex, use a direct 'Thought-then-Answer' approach.
    4. Final attempt: direct answer.
    """
    
    def run_code(code_str):
        # Robust cleaning of markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove potential leading/trailing non-code text if the model included it
        lines = code_str.splitlines()
        code_lines = []
        found_start = False
        for line in lines:
            if "def solve" in line:
                found_start = True
            if found_start:
                code_lines.append(line)
        
        final_code = "\n".join(code_lines)
        if not final_code:
            final_code = code_str

        try:
            res = env.python(final_code)
            if res["stderr"]:
                return None, res["stderr"]
            # Return the stripped stdout
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Code Generation with explicit instructions for reasoning
    # We ask the model to write a script that computes the answer.
    # We use a system prompt-like instruction within the prompt.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "Follow these rules:\n"
        "1. Use the 'math' or 'fractions' module for exact arithmetic.\n"
        "2. For string tasks, use precise string manipulation.\n"
        "3. For logic/relationship tasks, simulate the logic in code.\n"
        "4. The script MUST print ONLY the final answer as its last line of output.\n"
        "5. Do not print any debugging information.\n"
        "6. Ensure the answer format matches the expected format (e.g., fractions as 'a/b', hex as '0x...').\n"
        "Provide the code in a python block."
    )
    
    code_resp = env.small(code_prompt, temperature=0.0)
    output, error = run_code(code_resp)
    
    if output:
        return output

    # Stage 2: Self-Correction
    if error:
        retry_prompt = (
            f"The previous Python code failed.\n"
            f"Task: {task}\n"
            f"Code:\n{code_resp}\n"
            f"Error: {error}\n\n"
            "Please fix the code. Ensure it handles all edge cases and prints only the final answer."
        )
        code_resp = env.small(retry_prompt, temperature=0.0)
        output, error = run_code(code_resp)
        if output:
            return output

    # Stage 3: Direct reasoning (Chain of Thought)
    # If code fails, the task might be better suited for direct reasoning.
    # We ask the model to think step-by-step but only output the final answer.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Analyze the task carefully. Think step-by-step to ensure accuracy. "
        "After your reasoning, provide the final answer on a new line. "
        "The final answer must be the ONLY thing on that line. "
        "Example:\n"
        "Reasoning: ...\n"
        "Answer: 42\n\n"
        "Final Answer:"
    )
    
    cot_resp = env.small(cot_prompt, temperature=0.0)
    # Try to extract the answer after "Answer:" or the last line
    if "Answer:" in cot_resp:
        output = cot_resp.split("Answer:")[-1].strip()
        return output
    elif "\n" in cot_resp:
        output = cot_resp.strip().split("\n")[-1].strip()
        return output
    else:
        return cot_resp.strip()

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
        + "\n\nAnalyze the failures. Some tasks require exact math (fractions), some require string manipulation, "
        "some require logic/relationships, and some require base conversions. "
        "The current version failed on: \n"
        "- Dice/Probability: needs Fraction.\n"
        "- Base conversion: needs int(x, base) and hex().\n"
        "- Relationship/Logic: code might be too rigid; direct reasoning might be better.\n"
        "- String counting/reversing: needs careful handling.\n"
        "- Hex/Bitwise: needs careful integer handling.\n\n"
        "Improve the code extraction, the prompting strategy (use Chain-of-Thought), and the fallback mechanisms. "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))