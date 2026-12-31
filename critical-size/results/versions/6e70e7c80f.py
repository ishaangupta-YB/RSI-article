
"""Version 2: Improved solve() using a self-correcting agentic loop with Python execution and multi-step reasoning."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback for different markdown styles
        import re
        code_blocks = re.findall(r"```python\n(.*?)\n```", reply, re.DOTALL)
        if code_blocks:
            return code_blocks[0]
        raise ValueError("no file in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """
    Answer one task using a robust multi-step approach:
    1. Ask the small model to generate a Python script to solve the problem.
    2. Execute the script.
    3. If execution fails or output is suspicious, attempt to debug the code.
    4. If code-based approach fails, use the small model for direct reasoning.
    """

    def try_code_execution(prompt_suffix):
        """Helper to attempt code generation and execution."""
        prompt = (
            "You are a Python expert. Solve the following task by writing a complete, standalone Python script. "
            "The script must: \n"
            "1. Perform all necessary calculations/logic.\n"
            "2. Print ONLY the final answer to stdout.\n"
            "3. Handle edge cases (e.g., hex formatting, large numbers, probability fractions).\n"
            "4. Use standard libraries only.\n\n"
            "TASK: " + task + "\n" + prompt_suffix + "\n\n"
            "PYTHON CODE:\n"
        )
        
        code_attempt = env.small(prompt, temperature=0.0)
        
        # Clean code attempt
        if "```python" in code_attempt:
            code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
        elif "```" in code_attempt:
            code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
        code_attempt = code_attempt.strip()

        try:
            result = env.python(code_attempt)
            if result["stderr"] == "" and result["stdout"].strip():
                ans = result["stdout"].strip()
                # Strip potential quotes or extra text from output
                if (ans.startswith('"') and ans.endswith('"')) or (ans.startswith("'") and ans.endswith("'")):
                    ans = ans[1:-1]
                return ans, True
        except Exception:
            pass
        return None, False

    # Step 1: Try generating code directly
    ans, success = try_code_execution("")
    if success:
        return ans

    # Step 2: If failed, try to ask the small model to debug its own logic or use a different approach
    # We provide the task and ask for a 'thinking' process followed by code.
    debug_prompt = (
        "The previous attempt to solve this task via code failed. "
        "Please think step-by-step about the logic required, then write a Python script to compute the final answer. "
        "The script must print ONLY the final answer.\n\n"
        "TASK: " + task
    )
    
    # We use a slightly more complex prompt to encourage reasoning
    code_attempt = env.small(debug_prompt, temperature=0.0)
    if "```python" in code_attempt:
        code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
    elif "```" in code_attempt:
        code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
    
    try:
        result = env.python(code_attempt.strip())
        if result["stderr"] == "" and result["stdout"].strip():
            return result["stdout"].strip().strip('"').strip("'")
    except Exception:
        pass

    # Step 3: Final Fallback - Direct small model call with strict formatting instructions
    fallback_prompt = (
        "Solve this task directly. Provide only the final answer, nothing else.\n"
        "TASK: " + task
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to improve the 'solve' function. "
        "The current version fails on: math (probability, base conversion), logic (family trees, social networks), "
        "and string manipulation (Caesar ciphers, reversing lists).\n\n"
        "CRITICAL IMPROVEMENTS NEEDED:\n"
        "1. The small model often fails at math. The 'solve' function must rely heavily on 'env.python'.\n"
        "2. When generating code, the prompt must explicitly demand that the script handles specific formats "
        "(like hex '0x...', fractions '1/2', or specific string formats).\n"
        "3. Implement a loop or a more robust retry mechanism where if the first code attempt fails, "
        "the agent tries to 'reason' first then 'code'.\n"
        "4. Ensure the code extraction is robust to different markdown styles.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
