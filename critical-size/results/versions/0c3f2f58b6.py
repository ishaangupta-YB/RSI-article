
"""Version 2: Enhanced solve() with iterative code refinement and multi-step reasoning."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def solve(task, env):
    """
    Answer one task using an iterative code-generation and execution loop.
    1. Generate a Python script to solve the task.
    2. Execute the script.
    3. If it fails or produces nonsense, refine the prompt and try again.
    4. Fallback to direct small model answering if code fails repeatedly.
    """

    def try_code_approach(task, env):
        # Attempt 1: Direct code generation
        prompts = [
            (
                "You are a Python expert. Solve the following task by writing a complete Python script. "
                "The script must be self-contained and print ONLY the final answer to stdout. "
                "Do not include any explanations, markdown, or extra text. "
                "If the answer requires specific formatting (like hex '0x...' or a fraction '1/2'), "
                "ensure the print statement outputs exactly that format.\n\n"
                "TASK: " + task + "\n\n"
                "PYTHON CODE:"
            ),
            (
                "Write a Python script to solve this task. "
                "Think step by step inside the script using comments. "
                "The final answer must be printed at the end. "
                "TASK: " + task + "\n\n"
                "PYTHON CODE:"
            )
        ]

        for prompt in prompts:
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
                    # Heuristic: if stdout is extremely long, it might be a dump rather than an answer
                    if len(ans) < 500:
                        return ans
            except Exception:
                continue
        return None

    # Try the code approach
    code_result = try_code_approach(task, env)
    if code_result:
        return code_result

    # If code fails, try a more structured reasoning approach via the small model
    # This is a "Chain of Thought" fallback
    reasoning_prompt = (
        "Solve the following task step-by-step. "
        "After your reasoning, provide the final answer on a new line starting with 'FINAL_ANSWER: '.\n\n"
        "TASK: " + task + "\n\n"
        "REASONING:"
    )
    
    reasoning_output = env.small(reasoning_prompt, temperature=0.0)
    if "FINAL_ANSWER:" in reasoning_output:
        ans = reasoning_output.split("FINAL_ANSWER:")[-1].strip()
        return ans

    # Final Fallback: Direct answer
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Your goal is to improve the 'solve' function to handle a wider variety of tasks, "
        "especially math, logic, base conversions, and probability, by using the 'env.python' tool effectively.\n\n"
        "RULES:\n"
        "- env.small: weak, unreliable at math, good at short Python.\n"
        "- env.python: runs Python code. Use this for math/logic!\n"
        "- env.big: your current intelligence (used only in improve).\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "ANALYSIS OF FAILURES:\n"
        "1. Logic/Math: Small model failed to calculate (e.g., legs, probability, dice, time calculation).\n"
        "2. Formatting: Small model failed to match exact hex (0x...) or string formats.\n"
        "3. Complexity: The task required more than a simple one-liner script.\n"
        "4. Reasoning: The model failed to correctly interpret relationships (e.g., siblings, marriage).\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Use multiple prompt templates for code generation (direct vs. step-by-step).\n"
        "- Ensure the code generation instructions emphasize strict output formatting (hex, fractions, etc.).\n"
        "- Implement a 'Chain of Thought' fallback where the small model is asked to reason before providing a 'FINAL_ANSWER:'.\n"
        "- Add a refinement loop if the first code attempt fails.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
