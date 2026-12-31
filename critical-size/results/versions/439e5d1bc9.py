"""Version 3. Improved solve() using a multi-stage reasoning-then-coding approach and enhanced extraction."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        if "```" in reply:
            parts = [reply.split("```")[1].split("```")[0]]
        else:
            return reply # Return whole thing if no blocks found
            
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
    Improved solve() strategy:
    1. Use a 'Chain of Thought' prompt to let the small model reason before coding.
    2. Use Python for all math, logic, and complex string manipulations.
    3. Implement a robust code extractor and runner.
    4. If code fails, use a structured retry.
    5. If code is not viable, use a direct reasoning prompt.
    """
    
    def run_code(code_str):
        # Robust extraction of code from potential markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove any leading/trailing non-code text that might be in the block
        lines = code_str.splitlines()
        cleaned_lines = []
        started = False
        for line in lines:
            if "import" in line or "def" in line or "class" in line or "=" in line or "print" in line or "return" in line or "#" in line:
                started = True
            if started:
                cleaned_lines.append(line)
        code_str = "\n".join(cleaned_lines)

        try:
            res = env.python(code_str)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Thought + Code
    # We ask the model to think step-by-step in a comment or block, then write the code.
    # This helps the small model avoid immediate logic errors.
    prompt = (
        f"Task: {task}\n\n"
        "Follow these steps:\n"
        "1. Analyze the task carefully. Think about the logic, math, or transformations needed.\n"
        "2. Write a Python script that implements this logic.\n"
        "3. The script MUST print the final answer as its ONLY output.\n"
        "4. For math, use high precision or the 'fractions' module for probabilities.\n"
        "5. For hex/base conversions, use built-in functions like hex() or int(n, base).\n"
        "6. For string tasks, perform the exact manipulation requested.\n\n"
        "Provide your reasoning in comments within the code block, then the code itself.\n"
        "Use the format:\n"
        "```python\n"
        "# Reasoning...\n"
        "import ...\n"
        "print(answer)\n"
        "```"
    )
    
    code_resp = env.small(prompt, temperature=0.0)
    output, error = run_code(code_resp)
    
    if output:
        return output

    # Stage 2: Self-Correction (Retry with error context)
    if error:
        prompt_retry = (
            f"The previous Python code failed.\n"
            f"Task: {task}\n"
            f"Code attempted:\n{code_resp}\n"
            f"Error received: {error}\n\n"
            "Please fix the code. Ensure it handles edge cases and prints ONLY the final answer.\n"
            "Provide the corrected code in a ```python block."
        )
        code_resp = env.small(prompt_retry, temperature=0.0)
        output, error = run_code(code_resp)
        if output:
            return output

    # Stage 3: Direct Reasoning Fallback
    # If coding fails, we try to get a direct answer, but we prompt for 'thinking' to improve accuracy.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Think step by step to find the answer. "
        "Finally, provide the answer on its own line. "
        "If the task asks for a specific format (like a fraction, hex, or a single word), follow it exactly."
    )
    # We use a slightly higher temperature for variety in reasoning if needed, 
    # but 0.0 is safer for consistency.
    raw_fallback = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Attempt to extract the last line if the model provided reasoning + answer
    lines = [l.strip() for l in raw_fallback.splitlines() if l.strip()]
    if lines:
        # If the last line looks like an answer (not a long sentence), return it.
        # This is a heuristic.
        return lines[-1]
    return raw_fallback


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
        + "\n\nAnalyze why the previous version failed. Common reasons: \n"
        "- Small model failed to write correct code for math/logic (e.g. dice probabilities, bitwise ops).\n"
        "- Small model's output format was wrong (e.g. returning a list instead of a word, or extra text).\n"
        "- Small model failed on simple reasoning/logic tasks (e.g. family trees, counting legs).\n"
        "- Small model failed on string manipulations (e.g. reversing, Caesar cipher).\n\n"
        "Improve the prompting, the error handling, or the strategy. "
        "Try to make the Python generation more robust and the fallback more precise."
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))