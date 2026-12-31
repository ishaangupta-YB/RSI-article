
"""Version 2. Improved solve() with a multi-stage reasoning loop and robust Python execution."""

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
    1. Try to write a Python script to solve the problem (best for math/logic).
    2. If that fails, use a 'Chain of Thought' approach via the small model to reason, 
       then use Python to verify or finalize calculations if needed.
    3. If all else fails, a direct attempt.
    """

    def run_python_attempt(prompt_for_code):
        """Helper to attempt code generation and execution."""
        code_reply = env.small(prompt_for_code, temperature=0.0)
        # Extraction logic
        code = ""
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in code_reply:
            code = code_reply.split("```")[1].split("```")[0].strip()
        else:
            code = code_reply.strip()
        
        # Clean common mistakes like extra text before/after code
        if "import" not in code and "def" not in code and "print" not in code:
            # If it looks like it's just a snippet, try to wrap it
            if not code.startswith("#"):
                code = f"import math\n{code}"

        try:
            # Limit to 1 run per attempt to save budget
            result = env.python(code)
            if result["stderr"] == "":
                # Try to extract the last line or the only line that looks like an answer
                lines = [l.strip() for l in result["stdout"].splitlines() if l.strip()]
                if lines:
                    return lines[-1]
        except Exception:
            pass
        return None

    # STRATEGY 1: Pure Python Scripting (Best for math, bitwise, counting, algorithms)
    # We ask the model to be extremely precise.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print the final answer and nothing else. "
        "Use the standard library. For math problems, use exact fractions or high precision. "
        "For probability, calculate the exact value. "
        "For logic/relationships, model the entities in code. "
        "Final answer should be printed via print()."
    )
    
    ans = run_python_attempt(python_prompt)
    if ans:
        return ans

    # STRATEGY 2: Reasoning + Python (Chain of Thought)
    # If the task is complex (like the Caesar cipher or complex logic), 
    # we ask the small model to reason first, then try to extract the answer.
    # Since we only have 3 calls, we use the second call for a more structured prompt.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Step 1: Think step-by-step about the task. "
        "Step 2: If there is math, perform it carefully. "
        "Step 3: Provide the final answer clearly at the end. "
        "Format: 'Final Answer: <answer>'"
    )
    
    cot_reply = env.small(cot_prompt, temperature=0.0)
    if "Final Answer:" in cot_reply:
        return cot_reply.split("Final Answer:")[-1].strip()

    # STRATEGY 3: Fallback - Direct Small Model Call
    # Just in case, try a very direct prompt.
    return env.small(f"Task: {task}\nAnswer with only the final result.", temperature=0.0)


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
        + "\n\nANALYSIS OF FAILURES:\n"
        "- Math/Probability: The model might be rounding or using incorrect logic. Use Python's `fractions` or `decimal` modules.\n"
        "- Logic/Relationships: The model might misinterpret social connections. Use Python objects/classes to model the network.\n"
        "- String/Cipher: The model failed on Caesar cipher. Ensure the Python approach handles character shifts.\n"
        "- Formatting: The model might return 'married' instead of 'husband'. Emphasize exact string matching.\n"
        "- Bitwise: The model failed on signed integers. Use Python's bitwise ops carefully.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Improve the Python code generation prompt to be more explicit about using `fractions.Fraction` for probability and `math` for precision.\n"
        "2. Implement a more robust way to extract the answer from the Python output.\n"
        "3. If the first Python attempt fails, try a second attempt with a different prompt style (e.g., 'Think step by step').\n"
        "4. Add a specific instruction to the small model to handle 'exact' requirements (like 'reduced fraction' or 'one word').\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
