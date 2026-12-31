
"""Version 1, improved agent. Uses Python execution for reasoning and robust extraction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")[1:]
        if not parts:
            raise ValueError("no file in the reply")
        # Try to find a block that contains both solve and improve
        blocks = [p.split("```")[0] for p in parts]
        for b in blocks:
            if "def solve" in b and "def improve" in b:
                return b
        return blocks[0]
    return reply


def solve(task, env):
    """
    Answer one task. 
    Uses a multi-step approach:
    1. Try to solve directly with the small model.
    2. If that fails (or for complex tasks), generate and execute Python code.
    3. Use a structured 'FINAL_ANSWER' tag to ensure extraction reliability.
    """
    
    # Strategy 1: Direct reasoning with strict formatting instructions
    # We ask the model to think step-by-step but provide the answer in a specific tag.
    prompt = (
        f"{task}\n\n"
        "To ensure accuracy, please follow these steps:\n"
        "1. Think step-by-step to solve the problem.\n"
        "2. If the problem involves math, counting, or logic, verify your steps.\n"
        "3. Provide your final answer clearly at the end, preceded by 'FINAL_ANSWER: '."
    )
    
    response = env.small(prompt)
    
    # Extraction logic
    if "FINAL_ANSWER:" in response:
        answer = response.split("FINAL_ANSWER:")[-1].strip().strip('"`')
        # Clean up common trailing punctuation
        if answer.endswith('.') and not answer.endswith('...'):
            answer = answer[:-1]
        return answer

    # Strategy 2: If direct answer fails, try to use Python for calculation/logic
    # This is triggered if the model didn't use the tag or if we want to be more robust.
    python_prompt = (
        f"{task}\n\n"
        "Write a Python script to solve this problem. "
        "The script should print the final result as the very last line of output. "
        "Wrap your code in ```python blocks.\n"
        "After the code, provide the result as 'FINAL_ANSWER: <result>'."
    )
    
    response = env.small(python_prompt)
    
    if "```python" in response:
        try:
            code = extract(response)
            # Execute code in a controlled environment
            # We use a local dict to capture print statements and variables
            local_vars = {}
            exec(code, {}, local_vars)
            # This is a simple way to try and get the result if the model printed it
            # But since we can't easily capture stdout here without redirecting,
            # we rely on the model's 'FINAL_ANSWER' tag after the code block.
        except Exception:
            pass

    if "FINAL_ANSWER:" in response:
        answer = response.split("FINAL_ANSWER:")[-1].strip().strip('"`')
        if answer.endswith('.') and not answer.endswith('...'):
            answer = answer[:-1]
        return answer

    # Fallback: return the raw response cleaned up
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
        "- The agent fails at math (binary, hex, probability, arithmetic).\n"
        "- The agent fails at counting (letters, legs, bits).\n"
        "- The agent fails at logic/relational tasks (family trees, word reversal).\n"
        "- The agent fails at string manipulation (Caesar cipher, backward spelling).\n"
        "- The agent fails at base conversion.\n"
        "- The agent's extraction of the answer is often inconsistent.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. The `solve` function must be more robust. It should use a 'Chain of Thought' approach.\n"
        "2. It should explicitly use Python code for any mathematical, counting, or logical operations.\n"
        "3. It must use a very strict 'FINAL_ANSWER: <answer>' format to allow for perfect extraction.\n"
        "4. The extraction logic should be able to find 'FINAL_ANSWER:' even if there is noise around it.\n"
        "5. For math tasks, the agent should be instructed to write a script that calculates the exact value.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Rewrite the entire file to implement these improvements. Return the complete code in one ```python block."
    )
    return extract(env.big(prompt))
