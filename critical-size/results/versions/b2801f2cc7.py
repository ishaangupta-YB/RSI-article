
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
    Answer one task. Uses a multi-step process: 
    1. Use the small model to generate a Python script to solve the task.
    2. Execute the script.
    3. If it fails or seems wrong, attempt a self-correction loop.
    4. Final fallback to direct LLM answering.
    """
    
    def get_code(prompt):
        resp = env.small(prompt, temperature=0.0)
        if "```python" in resp:
            return resp.split("```python")[1].split("```")[0].strip()
        if "```" in resp:
            return resp.split("```")[1].split("```")[0].strip()
        return resp.strip()

    # Step 1: Generate initial code
    # We instruct the model to be very careful about types and formatting.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must print ONLY the final answer to stdout. "
        "Use standard library only. Be precise with calculations and string formatting. "
        "If the task asks for a specific format (e.g., hex, comma-separated), ensure the script prints it exactly."
    )
    
    code = get_code(prompt)
    
    # Step 2: Execute and potentially refine
    for attempt in range(2):
        try:
            res = env.python(code, stdin="")
            if res["stderr"]:
                # Feedback loop for syntax or runtime errors
                fix_prompt = (
                    f"The previous code failed:\n{code}\n\n"
                    f"Error: {res['stderr']}\n\n"
                    f"Task: {task}\n\n"
                    "Fix the code and provide the corrected version. Print only the final answer."
                )
                code = get_code(fix_prompt)
                continue
            
            if res["stdout"].strip():
                return res["stdout"].strip()
        except Exception:
            pass
        
    # Final Fallback: Direct LLM answer if code fails
    return env.small(task + "\n\nProvide the final answer only.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
