
"""Version 1, improved to handle math, logic, and extraction more robustly."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")[1:]
        blocks = [( "```python").join(parts).rsplit("```", 1)[0]] + [p.split("```", 1)[0] for p in parts]
        for b in blocks:
            try:
                compile(b, "agent.py", "exec")
                return b
            except:
                continue
    return reply


def solve(task, env):
    """
    Answer one task using a multi-step approach:
    1. Attempt to use Python for math, logic, or complex counting.
    2. Attempt to solve directly if Python is overkill.
    3. Use a structured prompt to ensure the final answer is easily extractable.
    """
    
    # Strategy: Ask the model to use a Python tool to verify its logic, 
    # especially for math, probability, and string manipulation.
    
    prompt = (
        f"{task}\n\n"
        "To ensure accuracy, please follow these steps:\n"
        "1. If the task involves math, probability, counting, or complex logic, write a Python script to calculate the answer.\n"
        "2. Run the script (mentally or explicitly) to find the result.\n"
        "3. Provide your final answer clearly at the end.\n"
        "4. Format your final answer as: FINAL_ANSWER: <result>\n"
        "Only provide the FINAL_ANSWER in the requested format (e.g., a fraction, a hex value, a single word, etc.)."
    )

    # Call 1: Try to get the answer using the structured prompt
    response = env.small(prompt)
    
    # Extraction logic for FINAL_ANSWER
    if "FINAL_ANSWER:" in response:
        return response.split("FINAL_ANSWER:")[-1].strip().strip('`').strip()

    # Fallback 1: If the model didn't use the tag, try to find a single line or the last part of the response
    lines = [l.strip() for l in response.split('\n') if l.strip()]
    if lines:
        # If the last line looks like a standalone answer (no period, or very short)
        last_line = lines[-1]
        if len(last_line) < 50:
            return last_line
        # Otherwise, just return the whole thing and hope for the best
        return lines[-1]

    return response.strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI agent developer. You are improving a self-improving agent.\n"
        "The current version has a score of " + str(report["score"]) + ".\n\n"
        "ANALYSIS OF FAILURES:\n" + cases + "\n\n"
        "INSTRUCTIONS:\n"
        "1. The current `solve` function is too naive. It just passes the task to the small model.\n"
        "2. The failures show the model struggles with: math (probability, bitwise), counting, string reversal, and logic puzzles.\n"
        "3. Improve `solve` to: \n"
        "   - Use a 'Chain of Thought' or 'Python-first' prompting strategy.\n"
        "   - Explicitly instruct the model to use Python for any calculation.\n"
        "   - Implement a more robust extraction mechanism for a 'FINAL_ANSWER:' tag.\n"
        "   - Handle different types of output (hex, fractions, strings) by being very specific in the prompt.\n"
        "4. You may also improve `extract` to be more resilient.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))

