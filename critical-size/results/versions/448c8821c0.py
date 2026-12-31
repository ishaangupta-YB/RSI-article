
"""Version 2: Improved solve() with robust code generation, multi-step reasoning, and error recovery."""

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
    Answer one task using a multi-stage approach:
    1. Attempt to generate a Python script to solve the problem.
    2. Use the small model to 'think' through the logic before writing code (Chain of Thought).
    3. Execute the code via env.python.
    4. If execution fails or result is suspicious, try a direct small model call.
    5. If direct call is too verbose, try to extract just the answer.
    """

    # Stage 1: Chain of Thought + Code Generation
    # We ask the small model to reason first, then provide the code.
    # This significantly helps with logic and math.
    prompt = (
        "You are an expert Python programmer and mathematician. "
        "Solve the task by following these steps:\n"
        "1. Analyze the task and write a brief step-by-step reasoning (Chain of Thought).\n"
        "2. Write a complete Python script that implements this reasoning.\n"
        "3. The script MUST print ONLY the final answer to stdout.\n"
        "4. For math, probability, or base conversions, use exact calculations (e.g., fractions or high precision).\n"
        "5. For hex/binary, ensure the output matches the requested format.\n\n"
        "TASK: " + task + "\n\n"
        "REASONING AND CODE:"
    )
    
    response = env.small(prompt, temperature=0.0)
    
    # Attempt to extract code from the response
    code_attempt = ""
    if "```python" in response:
        code_attempt = response.split("```python")[1].split("```")[0].strip()
    elif "```" in response:
        code_attempt = response.split("```")[1].split("```")[0].strip()
    else:
        # If no code block, the model might have just written code directly
        code_attempt = response.strip()

    # If the response contains "REASONING" and "CODE", try to isolate the code block
    if "CODE:" in response.upper():
        parts = response.upper().split("CODE:")
        # Find the actual code block in the original response
        if "```python" in response:
            code_attempt = response.split("```python")[1].split("```")[0].strip()
        elif "```" in response:
            code_attempt = response.split("```")[1].split("```")[0].strip()

    # Stage 2: Execution
    if code_attempt:
        try:
            # Clean up common mistakes in code generation
            # (e.g., if the model included the reasoning inside the code block)
            # We try to execute it.
            result = env.python(code_attempt)
            if result["stderr"] == "" and result["stdout"].strip():
                ans = result["stdout"].strip()
                # If the output is a long explanation, it's likely a failure of the "print only answer" instruction
                if len(ans) < 200:
                    return ans
        except Exception:
            pass

    # Stage 3: Fallback - Direct Small Model Call with strict formatting instructions
    fallback_prompt = (
        "Task: " + task + "\n"
        "Provide only the final answer. Do not include any explanation, preamble, or extra text."
    )
    ans = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Final attempt to clean up common conversational filler in fallback
    if ans.startswith("The answer is") or ans.startswith("The result is"):
        ans = ans.split("is")[-1].strip().strip('.')
    
    return ans


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to improve the 'solve' function.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "ANALYSIS OF FAILURES:\n"
        "- Some tasks require complex logic (dice probability, binary swaps) that the small model fails at without step-by-step reasoning.\n"
        "- Some tasks require specific formatting (hex, fractions, comma-separated lists).\n"
        "- The small model often includes conversational text even when told not to.\n"
        "- Base conversion and math require careful Python implementation.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Implement a 'Chain of Thought' prompt for the small model. Ask it to reason first, then write code.\n"
        "2. Ensure the code execution step is robust. If the model provides reasoning AND code, extract only the code.\n"
        "3. In the fallback mode, use even stricter instructions to get just the answer.\n"
        "4. If the code execution returns a result that looks like a sentence (too long), treat it as a failure and try the fallback.\n"
        "5. Add a cleaning step for the final answer to remove common prefixes like 'The answer is'.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
