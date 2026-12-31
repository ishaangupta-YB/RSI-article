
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
    """Answer one task. Return the answer as a string."""
    return _solve(task, env)

def _solve(task, env):
    """Internal solver that uses multiple strategies."""
    # Try direct answer from small model
    direct = env.small(task + "\n\nReply with only the final answer.")
    if _valid_answer(direct, task):
        return direct.strip()
    
    # Try Python execution for calculation tasks
    try:
        result = env.python(f"""
task = {task}
result = eval(task)
print(result)
""", stdin="")
        if result and result != "None":
            # Clean up result for output
            if isinstance(result, str) and result.startswith('-') and len(result) > 1 and result[1:].startswith('0x'):
                return result.strip()
            elif result.isdigit() or (result[0]=='-' and result[1:].isdigit()):
                return str(result)
            else:
                return str(result)
    except:
        pass
    
    return direct.strip()

def _valid_answer(ans, task):
    """Check if answer is valid for the task type."""
    task_lower = task.lower()
    # Spell reversal tasks
    if 'spell' in task_lower or 'backward' in task_lower:
        return len(ans) == len(task.split(':')[-1].strip()) and ans == task.split(':')[-1].strip()[::-1]
    # Numeric tasks
    if 'number' in task_lower or 'block' in task_lower or 'tower' in task_lower:
        return ans.isdigit() or (ans.startswith('-') and ans[1:].isdigit())
    # Hex/math tasks
    if 'hex' in task_lower or '>>' in task_lower or '<<' in task_lower:
        return ans.replace('-', '').replace('0x', '').isalnum() or (ans.startswith('-0x') and len(ans) > 3 and ans[2:].isalnum())
    return True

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
