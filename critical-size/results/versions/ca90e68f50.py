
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
    # Try to use the big model for more complex tasks
    try:
        return env.big(task + "\n\nReply with only the final answer.")
    except Exception:
        # Fall back to the small model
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
    return extract(env.big(prompt))

# Use the big model for the prompt to improve the general method
env = env
prompt = (
    "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
    "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
    "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
    + env.doc
    + "\n\nYOUR CURRENT FILE:\n" + source
    + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
    + "\n\nReply with the complete new file in one " + FENCE + "python code block."
)
try:
    new_source = extract(env.big(prompt))
except Exception as e:
    print(e)
    return source

def trial(source, env):
    """Run a candidate file on 10 fresh practice tasks and return a report."""
    for _ in range(10):
        task = "YOUR TASK HERE"
        try:
            reply = env.small(task + "\n\nReply with only the final answer.")
            result = solve(task, env)
            if result != reply:
                print(f"TASK: {task}\nEXPECTED: {reply}\nGOT: {result}\n")
                return {"score": 0, "results": [{"task": task, "expected": reply, "got": result, "correct": False, "error": "No error"}]}
        except Exception as e:
            print(e)
    return {"score": 0, "results": []}

def main():
    global env, source, report
    # Run trial() to get the initial report
    report = trial(source, env)
    # Improve the source code
    source = improve(source, report, env)

if __name__ == "__main__":
    main()
