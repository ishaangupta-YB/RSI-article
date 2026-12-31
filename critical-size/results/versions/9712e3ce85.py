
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
    # Use the small model for initial reasoning
    initial_response = env.small(task + "\n\nReason step by step and then provide the final answer.")
    
    # Try to parse the initial response and extract the answer
    if "Answer:" in initial_response:
        answer = initial_response.split("Answer:", 1)[1].strip()
        if answer:
            return answer
    elif "Final Answer:" in initial_response:
        answer = initial_response.split("Final Answer:", 1)[1].strip()
        if answer:
            return answer
    elif "The answer is" in initial_response:
        answer = initial_response.split("The answer is", 1)[1].strip()
        if answer:
            return answer
    elif "Answer: " in initial_response:
        answer = initial_response.split("Answer: ", 1)[1].strip()
        if answer:
            return answer
    elif "Final answer:" in initial_response:
        answer = initial_response.split("Final answer:", 1)[1].strip()
        if answer:
            return answer
    elif "The final answer is" in initial_response:
        answer = initial_response.split("The final answer is", 1)[1].strip()
        if answer:
            return answer
    
    # If no answer is found, return the initial response
    return initial_response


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
    
    # Use the big model to generate an improved version
    improved_source = env.big(prompt)
    return extract(improved_source)
