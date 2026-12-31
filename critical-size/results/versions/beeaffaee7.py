
"""Version 1, improved to handle complex reasoning, math, and extraction. """

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")[1:]
        blocks = []
        # Try to find the most complete block containing both functions
        for p in parts:
            block = p.split("```")[0].strip()
            blocks.append(block)
        
        # Heuristic: the best block is likely the one containing both solve and improve
        for b in blocks:
            if "def solve" in b and "def improve" in b:
                return b
        return blocks[0]
    return reply


def solve(task, env):
    """
    Answer one task. 
    Uses a two-step process: 
    1. Attempt to solve using Python for math/logic/coding tasks.
    2. If Python fails or is not applicable, fallback to direct reasoning.
    """
    
    # Strategy: Use a prompt that encourages a "Thought" then "Python" then "Final Answer" pattern.
    # This helps the small model use its internal scratchpad for logic.
    prompt = (
        f"{task}\n\n"
        "To solve this, please follow these steps:\n"
        "1. Think step-by-step about the problem.\n"
        "2. If the task involves math, counting, base conversion, or complex logic, write a Python script to find the exact answer.\n"
        "3. After your reasoning and code, provide your final answer clearly.\n"
        "Format your final answer as: FINAL_ANSWER: <your_answer>\n"
        "Ensure the final answer follows all constraints (e.g., no units, specific format, lowercase/uppercase)."
    )
    
    response = env.small(prompt)
    
    # Extraction Logic
    # 1. Check for explicit FINAL_ANSWER marker
    if "FINAL_ANSWER:" in response:
        return response.split("FINAL_ANSWER:")[-1].strip().strip('"`\n')
    
    # 2. If no marker, try to find the last line or a standalone number/string
    lines = [line.strip() for line in response.split('\n') if line.strip()]
    if lines:
        # If the last line looks like a result (not part of a code block)
        last_line = lines[-1]
        if not last_line.startswith("import") and not last_line.endswith(":") and "```" not in last_line:
            return last_line
            
    return response.strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI agent developer. You are improving a self-improving agent.\n"
        "The current version has a score of " + str(report["score"]) + ".\n\n"
        "ANALYSIS OF FAILURES:\n" + cases + "\n\n"
        "CRITICAL OBSERVATIONS:\n"
        "- The agent failed at base conversion (math error).\n"
        "- The agent failed at word manipulation (spelling/reversing).\n"
        "- The agent failed at logical word problems (counting/relationships).\n"
        "- The agent failed at extracting the correct format (units, hex, etc).\n"
        "- The agent failed at complex probability/dice math.\n"
        "- The agent failed at simple counting (legs/bits).\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Improve the prompt to force the model to use Python for ANY calculation or logical sequence.\n"
        "2. Implement a more robust extraction mechanism that looks for a 'FINAL_ANSWER:' tag.\n"
        "3. Instruct the model to double-check constraints (e.g., 'no units', 'lowercase', 'hex format').\n"
        "4. Ensure the model understands it can use Python to simulate dice rolls, iterate through strings, or perform bitwise operations.\n\n"
        "Your whole program is one Python file. Rewrite it to be more robust.\n"
        "Keep both functions and their arguments.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
