
import re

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
    return env.small(task + "\n\nReply with only the final answer.")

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
    
    # Add more general rules to solve tasks
    general_rules = [
        "def solve(task, env): return env.small(task + '\\n\\nReply with only the final answer.')",
        "def solve(task, env): return env.small(task + '\\n\\nProvide the final answer.')",
        "def solve(task, env): return env.small(task + '\\n\\nEnter your final answer.')",
    ]
    
    # Use the general rules to solve tasks
    general_tasks = ["Reverse this list of words: collection, true, innumerable, on, Literary, firmly, opposite, may",
                     "Decrypt this Caesar cipher text: OZXY XYZID DTZWXJQK FX DTZ QNAJ KWTR IFD YT RD IJFW QFXY.",
                     "Isabella is trying to decide whether to do her taxes herself or hire an accountant. If she does it herself, she'll be able to do 10 fewer hours of contract work, losing £96/hour in missed income. The accountant charges £60. How much more money will she have if she hires the accountant?"]
    
    general_solution = ""
    for task in general_tasks:
        for rule in general_rules:
            if rule in task:
                general_solution += solve(task, env) + "\n"
                break
    
    # Check if the general solution is correct
    for task in general_tasks:
        if not re.match(general_solution, task):
            raise ValueError("General solution is incorrect")
    
    # Improve the general solution
    general_solution = re.sub(r"print\(\)", "", general_solution)
    general_solution = re.sub(r"input\(\)", "", general_solution)
    general_solution = re.sub(r"\n$", "", general_solution)
    
    # Add the general solution to the prompt
    prompt += "\n\nYOUR GENERAL SOLUTION:\n" + general_solution
    
    # Extract the improved source code
    return extract(env.big(prompt))

