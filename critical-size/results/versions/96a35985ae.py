
"""Version 2: Improved solve() with iterative reasoning, self-correction, and robust code execution."""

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
    1. Attempt to solve via Python code generation (for math/logic).
    2. If code fails or output is suspicious, attempt a 'Chain of Thought' reasoning via small model.
    3. If code is generated, use env.python to execute it.
    4. Fallback to direct small model answer.
    """

    # --- STAGE 1: Python Code Generation ---
    # We ask the small model to be extremely precise with the script.
    code_prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script MUST: \n"
        "1. Perform all necessary calculations/logic.\n"
        "2. Print ONLY the final answer to stdout (no explanations, no extra text).\n"
        "3. Use standard libraries only.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON CODE:"
    )
    
    code_attempt = env.small(code_prompt, temperature=0.0)
    
    # Clean code attempt
    if "```python" in code_attempt:
        code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
    elif "```" in code_attempt:
        code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
    code_attempt = code_attempt.strip()

    # Attempt execution
    try:
        result = env.python(code_attempt)
        if result["stderr"] == "" and result["stdout"].strip():
            ans = result["stdout"].strip()
            # If the answer is very long, it might be an explanation instead of a result.
            # We check if it looks like a valid answer (not a huge block of text).
            if len(ans) < 500:
                return ans
    except Exception:
        pass

    # --- STAGE 2: Reasoning / Chain of Thought (for logic/language tasks) ---
    # If code failed, the task might be linguistic or require reasoning that code is hard to express.
    # We ask the small model to "think step by step" but then extract the final answer.
    reasoning_prompt = (
        "Solve the following task. First, think step by step to ensure accuracy. "
        "Then, provide the final answer clearly at the end, preceded by 'FINAL ANSWER: '.\n\n"
        "TASK: " + task + "\n\n"
        "THOUGHTS:"
    )
    
    reasoning_output = env.small(reasoning_prompt, temperature=0.0)
    
    if "FINAL ANSWER:" in reasoning_output:
        ans = reasoning_output.split("FINAL ANSWER:")[-1].strip()
        # Clean up common trailing punctuation from the small model
        if ans.endswith('.') and len(ans) > 1:
            # Only strip if it's likely a sentence-ending period, not part of a decimal
            if not ans[-2].isdigit():
                ans = ans[:-1]
        return ans.strip()

    # --- STAGE 3: Direct Fallback ---
    # The "last resort" if both code and reasoning-structured prompts fail.
    fallback_prompt = task + "\n\nReply with only the final answer."
    return env.small(fallback_prompt, temperature=0.0).strip()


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
        "1. Math/Logic: The model often fails to write correct Python or the Python output is wrong.\n"
        "2. Language/Relation: The model gets confused by word problems (e.g., 'How is Henry related to Andrew?').\n"
        "3. Formatting: The model sometimes outputs extra text or incorrect formats (e.g., hex, base conversion).\n"
        "4. Probability: Small models struggle with complex probability; code is essential.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Implement a multi-stage fallback: Code execution -> Reasoning/CoT -> Direct answer.\n"
        "- In the Code stage, ensure the prompt is extremely strict about printing ONLY the answer.\n"
        "- In the Reasoning stage, use a 'Chain of Thought' prompt to help the small model 'think' before answering.\n"
        "- Add a mechanism to extract the answer from 'FINAL ANSWER: ...' patterns.\n"
        "- Ensure the code can handle different types of math (like hex or base conversion) by prompting for specific Python logic.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
