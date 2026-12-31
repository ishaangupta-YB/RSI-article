
"""Version 1: Improved solve() with Python execution for reasoning and verification."""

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
    Answer one task using a Chain-of-Thought approach and Python verification.
    The small model is unreliable at math and logic, so we use it to write 
    Python scripts to find the answer.
    """
    # Attempt 1: Direct answer (Fastest)
    prompt1 = f"{task}\n\nReply with only the final answer."
    ans = env.small(prompt1)
    
    # Attempt 2: Python script generation (Reliable for math/logic/string manipulation)
    # We ask the small model to write a script that prints the result.
    prompt2 = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. The script should print only the final answer. "
        "Use only the standard library. Do not include explanations, just code.\n"
        "Example: For 'What is 2+2?', write 'print(2+2)'"
    )
    
    # We try to use the small model to generate code. 
    # Since small model is "decent at writing short Python programs", we leverage this.
    code_reply = env.small(prompt2)
    
    # Try to extract and run code
    try:
        # Simple extraction for code block if the model uses one
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in code_reply:
            code = code_reply.split("```")[1].split("```")[0].strip()
        else:
            code = code_reply.strip()
            
        # Clean up potential markdown artifacts
        code = code.replace("python", "", 1) if code.startswith("python") else code
        
        result = env.python(code)
        if result["stderr"] == "":
            stdout = result["stdout"].strip()
            if stdout:
                return stdout
    except Exception:
        pass

    # Attempt 3: If code fails, use the small model to think step-by-step and then answer
    prompt3 = (
        f"Task: {task}\n\n"
        "Think step by step to solve this. Then, provide the final answer on a new line "
        "starting with 'ANSWER: '."
    )
    thought_reply = env.small(prompt3)
    if "ANSWER:" in thought_reply:
        return thought_reply.split("ANSWER:")[-1].strip()
    
    return ans


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy: The current version uses Python to solve tasks. Improve the way solve() interacts with the small model. "
        "Maybe it should try different prompts, or try to verify its own answers using Python more aggressively, "
        "or use a more robust way to extract code and answers. The small model is weak at math/logic but okay at Python. "
        "Make solve() more resilient to the small model's unreliability.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
