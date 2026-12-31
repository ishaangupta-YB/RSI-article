
FENCE = "`" * 3

def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]

def solve(task, env):
    try:
        # Try to solve using the big model first
        reply = env.big(task + "\n\nReply with only the final answer.")
        return reply
    except Exception:
        pass

    try:
        # If that fails, try the small model
        reply = env.small(task + "\n\nReply with only the final answer.")
        return reply
    except Exception:
        pass

    # If both fail, return an empty string
    return ""

def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)

    # First, use the big model to suggest improvements
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    suggestion = extract(env.big(prompt))

    # Then, use trial to test the suggested improvement
    trial_report = env.trial(suggestion)

    # Finally, use the big model again to refine the improvement based on the trial results
    refinement_prompt = (
        "You made the following changes to improve your performance, but the trial results were:\n"
        + str(trial_report["results"]) + "\n\n"
        "Refine your changes and reply with the complete new file in one " + FENCE + "python code block."
    )
    refinement = extract(env.big(refinement_prompt))

    return refinement
